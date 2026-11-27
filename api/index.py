from __future__ import annotations

# ruff: noqa: E402
import json
import os
import sys
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

# Ensure project root is in sys.path so Vercel Serverless Function finds backend modules
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

import httpx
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


@app.get("/")
@app.get("/api")
@app.get("/health")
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


@app.post("/chat")
@app.post("/api/chat")
def chat(payload: ChatRequest) -> dict[str, Any]:
    agent = get_agent()
    return agent.run(query=payload.query, session_id=payload.session_id)


@app.post("/pdf")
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


@app.get("/packs")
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


@app.post("/portals/check")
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


@app.get("/benchmarks")
@app.get("/api/benchmarks")
def get_benchmarks() -> dict[str, Any]:
    results_path = Path(parent_dir) / "benchmarks" / "results.json"
    if not results_path.exists():
        results_path = Path("benchmarks/results.json")
    if not results_path.exists():
        return {"available": False, "message": "Run benchmarks/run_civicbench.py to generate results."}
    data = json.loads(results_path.read_text(encoding="utf-8"))
    return {"available": True, **data}


@app.post("/transcribe")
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


@app.api_route("/webhooks/telegram/setup", methods=["GET", "POST"])
@app.api_route("/api/webhooks/telegram/setup", methods=["GET", "POST"])
async def setup_telegram_webhook(request: Request) -> dict[str, Any]:
    """Registers the Telegram webhook directly from Vercel cloud servers (bypassing local ISP DNS filters)."""
    settings = get_settings()
    if not settings.telegram_bot_token:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN not set on server environment"}

    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or "civicbridge-brown.vercel.app"
    proto = request.headers.get("x-forwarded-proto") or "https"
    webhook_url = f"{proto}://{host}/api/webhooks/telegram"

    api_url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/setWebhook"
    payload: dict[str, Any] = {"url": webhook_url}
    if settings.telegram_webhook_secret:
        payload["secret_token"] = settings.telegram_webhook_secret

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(api_url, json=payload)
            tg_data = resp.json()
            return {
                "ok": resp.is_success,
                "configured_webhook_url": webhook_url,
                "telegram_response": tg_data,
            }
    except (httpx.HTTPError, RuntimeError, ValueError) as exc:
        return {"ok": False, "configured_webhook_url": webhook_url, "error": str(exc)}


@app.get("/webhooks/telegram/info")
@app.get("/api/webhooks/telegram/info")
async def telegram_webhook_info() -> dict[str, Any]:
    settings = get_settings()
    if not settings.telegram_bot_token:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN not set on server environment"}
    api_url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/getWebhookInfo"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(api_url)
            return resp.json()
    except (httpx.HTTPError, RuntimeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


@app.post("/webhooks/telegram")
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


@app.get("/webhooks/whatsapp")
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


@app.post("/webhooks/whatsapp")
@app.post("/api/webhooks/whatsapp")
async def whatsapp_webhook(request: Request) -> dict[str, Any]:
    payload = await request.json()
    return await handle_whatsapp_webhook(payload=payload, agent=get_agent(), settings=get_settings())
