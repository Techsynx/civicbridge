from __future__ import annotations

from typing import Any

import httpx

from backend.agents.graph import CivicBridgeAgent
from backend.core.config import Settings


async def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str,
    settings: Settings,
) -> tuple[str | None, str | None]:
    """Transcribes voice notes using OpenAI or Groq Whisper when an API key is configured."""
    keys_to_try: list[tuple[str, str, str]] = []
    if settings.groq_keys:
        for k in settings.groq_keys:
            keys_to_try.append(("https://api.groq.com/openai/v1/audio/transcriptions", k, "whisper-large-v3-turbo"))
    elif settings.openai_api_key:
        endpoint = f"{settings.openai_base_url.rstrip('/')}/audio/transcriptions"
        keys_to_try.append((endpoint, settings.openai_api_key, "whisper-1"))
    else:
        return None, "Audio transcription requires OPENAI_API_KEY or GROQ_API_KEY."

    last_error: str | None = None
    for endpoint, api_key, model in keys_to_try:
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {api_key}"},
                    data={"model": model},
                    files={"file": (filename, audio_bytes, "audio/ogg")},
                )
                resp.raise_for_status()
                text = str(resp.json().get("text") or "").strip()
                if text:
                    return text, None
        except (httpx.HTTPError, ValueError) as exc:
            last_error = str(exc)
            continue

    return None, f"Transcription error: {last_error or 'All keys failed'}"


async def _download_telegram_file(bot_token: str, file_id: str) -> bytes | None:
    base = f"https://api.telegram.org/bot{bot_token}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        info = await client.get(f"{base}/getFile", params={"file_id": file_id})
        info.raise_for_status()
        file_path = info.json().get("result", {}).get("file_path")
        if not file_path:
            return None
        dl = await client.get(f"https://api.telegram.org/file/bot{bot_token}/{file_path}")
        dl.raise_for_status()
        return dl.content


async def _send_telegram_message(bot_token: str, chat_id: int | str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                url,
                json={"chat_id": chat_id, "text": text[:4096]},
            )
            resp.raise_for_status()
            return True
    except httpx.HTTPError:
        return False


async def handle_telegram_update(
    payload: dict[str, Any],
    agent: CivicBridgeAgent,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.has_telegram or not settings.telegram_bot_token:
        return {"ok": True, "status": "ready_for_token", "processed": False}

    message = payload.get("message") or payload.get("edited_message")
    if not isinstance(message, dict):
        return {"ok": True, "status": "ignored_non_message", "processed": False}

    chat_id = message.get("chat", {}).get("id")
    if chat_id is None:
        return {"ok": True, "status": "missing_chat_id", "processed": False}

    text = str(message.get("text") or "").strip()

    if text.startswith("/start"):
        welcome = (
            "CivicBridge Active (Zero-Knowledge Privacy Shield).\n"
            "Send your healthcare (Sehat Card), NADRA CNIC/FRC, tenant/labor, or HEC attestation question "
            "in English, Urdu, or Roman Urdu. CNICs and phone numbers are tokenized before any AI call."
        )
        sent = await _send_telegram_message(settings.telegram_bot_token, chat_id, welcome)
        return {"ok": True, "status": "welcome_sent", "delivered": sent, "processed": True}

    voice = message.get("voice") or message.get("audio")
    if not text and isinstance(voice, dict) and voice.get("file_id"):
        audio_bytes = await _download_telegram_file(
            settings.telegram_bot_token, str(voice["file_id"])
        )
        if audio_bytes:
            transcript, err = await transcribe_audio_bytes(audio_bytes, "voice.ogg", settings)
            if transcript:
                text = transcript
            else:
                await _send_telegram_message(
                    settings.telegram_bot_token,
                    chat_id,
                    f"Voice note received, but transcription is unavailable: {err}",
                )
                return {"ok": True, "status": "voice_untranscribed", "processed": True}

    if not text:
        return {"ok": True, "status": "empty_message", "processed": False}

    result = agent.run(query=text, session_id=f"tg:{chat_id}")
    sent = await _send_telegram_message(
        settings.telegram_bot_token, chat_id, str(result["answer"])
    )
    return {
        "ok": True,
        "status": "replied",
        "delivered": sent,
        "processed": True,
        "redacted_count": result["inspector"]["redacted_count"],
        "abstained": result["abstained"],
    }
