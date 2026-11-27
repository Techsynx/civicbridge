from __future__ import annotations

import json
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from backend.agents.graph import CivicBridgeAgent
from backend.channels.telegram import handle_telegram_update, transcribe_audio_bytes
from backend.channels.whatsapp import handle_whatsapp_webhook, verify_whatsapp_challenge
from backend.core.config import Settings, get_settings
from backend.tools.pdf_filler import build_checklist_pdf
from backend.tools.portal_checker import check_portal_status


@lru_cache(maxsize=1)
def get_agent() -> CivicBridgeAgent:
    return CivicBridgeAgent(settings=get_settings())


app = FastAPI(
    title="CivicBridge API",
    version="1.0.0",
    description="Zero-knowledge privacy-first civic, legal, and healthcare navigation API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=4000)
    session_id: str | None = Field(default=None, max_length=120)


class PdfRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=4000)
    session_id: str | None = Field(default=None, max_length=120)
    applicant_name: str | None = None
    cnic: str | None = None
    phone: str | None = None


class PortalCheckRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=500)


@app.get("/api/health")
def health() -> dict[str, Any]:
    settings: Settings = get_settings()
    agent = get_agent()
    active_packs = [p for p in agent.packs if not p.is_template]
    return {
        "status": "ok",
        "service": "civicbridge",
        "channels": settings.channel_status(),
        "packs_loaded": len(active_packs),
        "indexed_sections": len(agent.retriever.chunks),
    }


@app.post("/api/chat")
def chat(payload: ChatRequest) -> dict[str, Any]:
    agent = get_agent()
    return agent.run(query=payload.query, session_id=payload.session_id)


@app.post("/api/pdf")
def generate_pdf(payload: PdfRequest) -> Response:
    agent = get_agent()
    result = agent.run(query=payload.query, session_id=payload.session_id)
    sid = str(result["session_id"])

    vault_fields = agent.shield.get_rehydration_fields(sid)
    applicant_fields = {
        "name": payload.applicant_name or vault_fields["name"],
        "cnic": payload.cnic or vault_fields["cnic"],
        "phone": payload.phone or vault_fields["phone"],
    }

    pdf_bytes = build_checklist_pdf(
        case_id=uuid.uuid4().hex[:8].upper(),
        intent=str(result["intent"]),
        query=payload.query,
        answer=str(result["answer"]),
        citations=list(result["citations"]),
        applicant_fields=applicant_fields,
        helplines=agent.retriever.helplines_summary(),
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="civicbridge-checklist.pdf"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/packs")
def list_packs() -> dict[str, Any]:
    agent = get_agent()
    packs_payload = []
    for pack in agent.packs:
        packs_payload.append(
            {
                "pack_id": pack.pack_id,
                "name": pack.name,
                "version": pack.version,
                "jurisdiction": pack.jurisdiction,
                "languages": pack.languages,
                "description": pack.description,
                "is_template": pack.is_template,
                "helplines": pack.helplines,
                "allowed_portals": [
                    {"domain": p.domain, "url": p.url, "label": p.label}
                    for p in pack.allowed_portals
                ],
                "sections": [
                    {
                        "citation_id": c.citation_id,
                        "doc_id": c.doc_id,
                        "section": c.section,
                        "title": c.title,
                        "doc_title": c.doc_title,
                        "category": c.category,
                        "content": c.content,
                    }
                    for c in pack.chunks
                ],
                "raw_manifest_yaml": pack.raw_manifest_yaml,
                "raw_sample_md": pack.raw_sample_md,
            }
        )
    return {"packs": packs_payload}


@app.post("/api/portals/check")
def check_portal(payload: PortalCheckRequest) -> dict[str, Any]:
    agent = get_agent()
    allowed_domains = {
        portal.domain
        for pack in agent.packs
        if not pack.is_template
        for portal in pack.allowed_portals
    }
    res = check_portal_status(payload.url, allowed_domains)
    if not res.allowed:
        raise HTTPException(status_code=403, detail=res.error or "Portal blocked by SSRF policy")
    return res.to_dict()


@app.get("/api/benchmarks")
def get_benchmarks() -> dict[str, Any]:
    results_path = Path("benchmarks/results.json")
    if not results_path.exists():
        return {"available": False, "message": "Run benchmarks/run_civicbench.py to generate results."}
    data = json.loads(results_path.read_text(encoding="utf-8"))
    return {"available": True, **data}


@app.post("/api/transcribe")
async def transcribe_voice(file: Annotated[UploadFile, File()]) -> dict[str, Any]:
    settings = get_settings()
    audio_bytes = await file.read()
    if len(audio_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio file exceeds 10MB limit.")
    transcript, err = await transcribe_audio_bytes(
        audio_bytes=audio_bytes,
        filename=file.filename or "voice-note.webm",
        settings=settings,
    )
    if not transcript:
        return {"ok": False, "transcript": None, "error": err}
    return {"ok": True, "transcript": transcript}


@app.post("/api/webhooks/telegram")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, Any]:
    settings = get_settings()
    if (
        settings.telegram_webhook_secret
        and x_telegram_bot_api_secret_token != settings.telegram_webhook_secret
    ):
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret")
    payload = await request.json()
    return await handle_telegram_update(payload=payload, agent=get_agent(), settings=settings)


@app.get("/api/webhooks/whatsapp")
def whatsapp_verify(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> PlainTextResponse:
    ok, body = verify_whatsapp_challenge(
        mode=hub_mode,
        token=hub_verify_token,
        challenge=hub_challenge,
        settings=get_settings(),
    )
    if not ok:
        raise HTTPException(status_code=403, detail=body)
    return PlainTextResponse(body)


@app.post("/api/webhooks/whatsapp")
async def whatsapp_webhook(request: Request) -> dict[str, Any]:
    payload = await request.json()
    return await handle_whatsapp_webhook(payload=payload, agent=get_agent(), settings=get_settings())
