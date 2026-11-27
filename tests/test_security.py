from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from api.index import app
from backend.tools.portal_checker import validate_portal_url

client = TestClient(app)

ALLOWED = {
    "www.pmhealthprogram.gov.pk",
    "id.nadra.gov.pk",
    "eservices.hec.gov.pk",
}


@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8000/api/health",
        "http://localhost:3000/admin",
        "http://0.0.0.0:8080/",
        "http://[::1]/secret",
        "http://10.0.0.1/internal",
        "http://192.168.1.1/router",
        "http://172.16.0.5/vault",
        "file:///etc/passwd",
        "ftp://id.nadra.gov.pk/data",
        "https://evil.example.com/phish",
        "https://id.nadra.gov.pk.evil.com/login",
        "https://user:pass@id.nadra.gov.pk/",
        "https://id.nadra.gov.pk:8443/internal",
        "http://metadata.google.internal/computeMetadata/v1/",
    ],
)
def test_ssrf_blocks_internal_and_unlisted_urls(blocked_url: str) -> None:
    allowed, _, reason = validate_portal_url(blocked_url, ALLOWED)
    assert allowed is False
    assert reason is not None


def test_api_health_and_graceful_channels() -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["packs_loaded"] >= 1
    assert data["channels"]["web_sandbox"] == "active"


def test_api_chat_end_to_end_masks_pii_in_inspector_and_rehydrates_answer() -> None:
    resp = client.post(
        "/api/chat",
        json={
            "query": "My name is Ayesha Khan, CNIC 35202-1234567-1, urgent heart surgery on Sehat Card in Lahore."
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["abstained"] is False
    assert body["intent"] == "healthcare"
    assert len(body["citations"]) >= 1

    inspector = body["inspector"]
    assert "35202-1234567-1" not in inspector["sanitized_payload_for_llm"]
    assert "35202-1234567-1" not in inspector["llm_prompt"]
    assert "Ayesha Khan" not in inspector["llm_prompt"]
    assert "[CNIC_1]" in inspector["sanitized_payload_for_llm"]
    assert len(inspector["node_traces"]) == 6

    # Rehydrated answer is safe for the citizen view
    assert "35202-1234567-1" in body["answer"]


def test_api_pdf_generation_in_memory() -> None:
    resp = client.post(
        "/api/pdf",
        json={
            "query": "My name is Bilal Tariq, CNIC 35202-9988776-5, phone 0300-1122334. Sehat Card surgery documents?"
        },
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    reader = PdfReader(io.BytesIO(resp.content))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "CivicBridge" in text
    assert "Bilal Tariq" in text
    assert "35202-9988776-5" in text


def test_api_portals_check_rejects_ssrf_with_403() -> None:
    resp = client.post(
        "/api/portals/check",
        json={"url": "http://169.254.169.254/latest/meta-data/"},
    )
    assert resp.status_code == 403


def test_optional_telegram_webhook_graceful_when_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    from backend.core.config import get_settings

    get_settings.cache_clear()
    resp = client.post(
        "/api/webhooks/telegram",
        json={"message": {"chat": {"id": 12345}, "text": "Sehat Card help"}},
    )
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    get_settings.cache_clear()
