from __future__ import annotations

from typing import Any

import httpx

from backend.agents.graph import CivicBridgeAgent
from backend.core.config import Settings


def verify_whatsapp_challenge(
    mode: str | None,
    token: str | None,
    challenge: str | None,
    settings: Settings,
) -> tuple[bool, str]:
    expected = settings.whatsapp_verify_token
    if mode == "subscribe" and expected and token == expected and challenge:
        return True, challenge
    return False, "Verification failed"


async def handle_whatsapp_webhook(
    payload: dict[str, Any],
    agent: CivicBridgeAgent,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.has_whatsapp or not settings.whatsapp_token or not settings.whatsapp_phone_number_id:
        return {"ok": True, "status": "ready_for_token", "processed": False}

    entries = payload.get("entry") or []
    if not entries:
        return {"ok": True, "status": "no_entries", "processed": False}

    processed = 0
    for entry in entries:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for msg in value.get("messages") or []:
                if msg.get("type") != "text":
                    continue
                sender = str(msg.get("from") or "")
                body = str((msg.get("text") or {}).get("body") or "").strip()
                if not sender or not body:
                    continue
                result = agent.run(query=body, session_id=f"wa:{sender}")
                await _send_whatsapp_text(
                    token=settings.whatsapp_token,
                    phone_number_id=settings.whatsapp_phone_number_id,
                    recipient=sender,
                    text=str(result["answer"]),
                )
                processed += 1

    return {"ok": True, "status": "processed", "processed": processed > 0, "count": processed}


async def _send_whatsapp_text(
    token: str, phone_number_id: str, recipient: str, text: str
) -> bool:
    url = f"https://graph.facebook.com/v20.0/{phone_number_id}/messages"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "messaging_product": "whatsapp",
                    "to": recipient,
                    "type": "text",
                    "text": {"body": text[:4096]},
                },
            )
            resp.raise_for_status()
            return True
    except httpx.HTTPError:
        return False
