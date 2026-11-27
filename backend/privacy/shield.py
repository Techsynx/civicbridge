from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from backend.core.config import Settings, get_settings
from backend.core.storage import VaultStore, get_vault_store

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]")

_NON_NAME_WORDS = frozenset({
    "a", "an", "the", "is", "am", "are", "was", "were", "be", "been",
    "hai", "hain", "tha", "thi", "ka", "ki", "ke", "ko", "se", "mein", "par",
    "from", "in", "at", "on", "of", "for", "with", "and", "or", "but", "to",
    "cnic", "nic", "phone", "mobile", "cell", "contact", "email", "mail",
    "iban", "passport", "account", "acct", "card", "address", "house",
    "hospital", "surgery", "sehat", "nadra", "hec", "lahore",
    "karachi", "islamabad", "rawalpindi", "peshawar", "quetta", "multan",
    "punjab", "sindh", "kpk", "balochistan", "pakistan",
    "needs", "need", "needed", "want", "wants", "living", "lives", "residing",
    "aged", "age", "years", "year", "old", "urgent", "urgently", "suffering",
    "asking", "calling", "writing", "looking", "trying", "facing", "worried",
    "here", "unable", "eligible", "applying", "applied", "check", "help",
    "harassed", "threatening", "eviction", "landlord", "employer", "salary",
    "s/o", "d/o", "w/o", "c/o", "no", "number", "id",
})

_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:[\s\-]?[A-Z0-9]){10,26}\b")
_CNIC_SEPARATED_RE = re.compile(r"(?<!\d)\d{5}[\s._\-]+\d{7}[\s._\-]+\d(?!\d)")
_CNIC_COMPACT_RE = re.compile(r"(?<!\d)\d{13}(?!\d)")
_CNIC_SPACED_RE = re.compile(r"(?<!\d)(?:\d[\s._\-]*){12}\d(?!\d)")

_PASSPORT_PK_RE = re.compile(r"\b[A-Z]{2}\d{7}\b")
_PASSPORT_CTX_RE = re.compile(
    r"(?i)\b(?:passport|pp)\s*(?:no\.?|number|#)?\s*[:\-]?\s*([A-Z0-9]{6,10})\b"
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_EMAIL_OBFUSCATED_RE = re.compile(
    r"(?i)\b[A-Za-z0-9._%+\-]+\s*(?:\[at\]|\(at\))\s*[A-Za-z0-9.\-]+\s*(?:\[dot\]|\(dot\)|\.)\s*[A-Za-z]{2,}\b"
)

_PHONE_PK_INTL_RE = re.compile(
    r"(?<!\w)(?:\+|00)?92[\s.\-]?\(?0?3\d{2}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}\b"
)
_PHONE_PK_LANDLINE_RE = re.compile(
    r"(?<!\w)(?:\+|00)?92[\s.\-]?\(?0?(?:21|42|51|61|91|41|71|81)\)?[\s.\-]?\d{7,8}\b"
)
_PHONE_PK_LOCAL_RE = re.compile(
    r"\b0\s*3\s*\d\s*\d[\s.\-]?(?:\d[\s.\-]?){6}\d\b"
)
_PHONE_INTL_RE = re.compile(
    r"(?<!\w)\+\d{1,3}[\s.\-]?\(?\d{2,4}\)?[\s.\-]?\d{3,4}[\s.\-]?\d{3,4}\b"
)

_BANK_CTX_RE = re.compile(
    r"(?i)\b(?:account|acct|a/c|card)\s*(?:no\.?|number|#)?\s*[:\-]?\s*(\d[\d\s\-]{7,22}\d)\b"
)

_ADDRESS_CTX_RE = re.compile(
    r"(?i)\b(?:house|h\.?\s*no\.?|flat|apt|plot)\s*(?:no\.?|#)?\s*[A-Z0-9\-/]{1,10}"
    r"(?:\s*,\s*(?:street|st\.?|sector|block|phase|lane)\s*[A-Z0-9\-/]{1,12})+"
)

_NAME_LABELED_RE = re.compile(
    r"(?i)\b(?:my\s+name\s+is|mera\s+naam|applicant(?:'s)?\s+name|patient(?:'s)?\s+name|"
    r"father(?:'s)?\s+name|mother(?:'s)?\s+name|husband(?:'s)?\s+name|"
    r"name|applicant|patient|petitioner|complainant|s/o|d/o|w/o|c/o)\s*[:\-]?\s*"
    r"([A-Za-z][A-Za-z'\-]+(?:\s+[A-Za-z][A-Za-z'\-]+){0,3})"
)
_NAME_HONORIFIC_RE = re.compile(
    r"\b(?:Mr\.?|Mrs\.?|Ms\.?|Dr\.?)\s+([A-Z][a-zA-Z'\-]+(?:\s+[A-Z][a-zA-Z'\-]+){0,2})"
)
_NAME_IAM_RE = re.compile(
    r"\bI\s+am\s+([A-Z][a-zA-Z'\-]+(?:\s+[A-Z][a-zA-Z'\-]+){0,2})"
)

_CATEGORY_PRIORITY = {
    "IBAN": 100,
    "EMAIL": 95,
    "CNIC": 90,
    "PHONE": 85,
    "PASSPORT": 80,
    "BANK_ACCOUNT": 75,
    "ADDRESS": 70,
    "NAME": 60,
}


@dataclass(frozen=True)
class _Span:
    start: int
    end: int
    category: str
    value: str

    @property
    def priority(self) -> tuple[int, int]:
        return (_CATEGORY_PRIORITY.get(self.category, 0), self.end - self.start)


@dataclass
class TokenMetadata:
    token: str
    category: str
    masked_preview: str


@dataclass
class ShieldResult:
    session_id: str
    sanitized_text: str
    original_masked_preview: str
    redacted_count: int
    tokens: list[TokenMetadata] = field(default_factory=list)
    vault_backend: str = "memory_ttl"
    ttl_seconds: int = 900

    def to_inspector_dict(self) -> dict[str, object]:
        return {
            "session_id": self.session_id,
            "sanitized_payload_for_llm": self.sanitized_text,
            "original_masked_preview": self.original_masked_preview,
            "redacted_count": self.redacted_count,
            "tokens": [
                {
                    "token": item.token,
                    "category": item.category,
                    "masked_preview": item.masked_preview,
                }
                for item in self.tokens
            ],
            "vault_backend": self.vault_backend,
            "ttl_seconds": self.ttl_seconds,
        }


def _normalize_input(text: str) -> str:
    stripped = _ZERO_WIDTH_RE.sub("", text)
    # Translate fullwidth ASCII digits so obfuscated numerals cannot evade regexes.
    return stripped.translate(str.maketrans("０１２３４５６７８９", "0123456789"))


def _mask_value(category: str, value: str) -> str:
    if category == "CNIC":
        digits = re.sub(r"\D", "", value)
        if len(digits) == 13:
            return f"{digits[:2]}***-*******-{digits[-1]}"
    if category == "PHONE":
        digits = re.sub(r"\D", "", value)
        if len(digits) >= 7:
            return f"{digits[:2]}**-***-{digits[-3:]}"
    if category == "EMAIL" and "@" in value:
        local, domain = value.split("@", 1)
        prefix = local[:1] if local else "*"
        return f"{prefix}***@{domain}"
    if category in {"IBAN", "BANK_ACCOUNT", "PASSPORT"}:
        compact = re.sub(r"\s+", "", value)
        if len(compact) > 6:
            return f"{compact[:4]}***{compact[-2:]}"
    if category == "NAME":
        parts = value.split()
        return " ".join(f"{p[0]}{'*' * max(2, len(p) - 1)}" for p in parts)
    if len(value) <= 4:
        return "*" * len(value)
    return f"{value[:2]}***{value[-2:]}"


def _trim_name_candidate(raw_candidate: str) -> str:
    words = raw_candidate.strip().split()
    kept: list[str] = []
    for word in words:
        cleaned = word.strip(",.;:!?()[]{}").lower()
        if not cleaned or cleaned in _NON_NAME_WORDS:
            break
        kept.append(word.strip(",.;:!?()[]{}"))
    return " ".join(kept)


def _find_spans(text: str) -> list[_Span]:
    spans: list[_Span] = []

    for m in _IBAN_RE.finditer(text):
        val = m.group(0)
        if sum(ch.isdigit() for ch in val) >= 8:
            spans.append(_Span(m.start(), m.end(), "IBAN", val))

    for m in _EMAIL_RE.finditer(text):
        spans.append(_Span(m.start(), m.end(), "EMAIL", m.group(0)))

    for m in _EMAIL_OBFUSCATED_RE.finditer(text):
        spans.append(_Span(m.start(), m.end(), "EMAIL", m.group(0)))

    for regex in (_PHONE_PK_INTL_RE, _PHONE_PK_LANDLINE_RE, _PHONE_PK_LOCAL_RE, _PHONE_INTL_RE):
        for m in regex.finditer(text):
            val = m.group(0)
            if sum(ch.isdigit() for ch in val) >= 9:
                spans.append(_Span(m.start(), m.end(), "PHONE", val))

    for regex in (_CNIC_SEPARATED_RE, _CNIC_COMPACT_RE):
        for m in regex.finditer(text):
            spans.append(_Span(m.start(), m.end(), "CNIC", m.group(0)))

    for m in _CNIC_SPACED_RE.finditer(text):
        val = m.group(0)
        digits = re.sub(r"\D", "", val)
        prefix_idx = m.start() - 1
        preceded_by_plus = prefix_idx >= 0 and text[prefix_idx] == "+"
        if len(digits) == 13 and not preceded_by_plus and not digits.startswith(("03", "0092")):
            spans.append(_Span(m.start(), m.end(), "CNIC", val))

    for m in _PASSPORT_PK_RE.finditer(text):
        spans.append(_Span(m.start(), m.end(), "PASSPORT", m.group(0)))

    for m in _PASSPORT_CTX_RE.finditer(text):
        val = m.group(1)
        if sum(ch.isdigit() for ch in val) >= 2:
            spans.append(_Span(m.start(1), m.end(1), "PASSPORT", val))

    for m in _BANK_CTX_RE.finditer(text):
        val = m.group(1).strip()
        if sum(ch.isdigit() for ch in val) >= 8:
            spans.append(_Span(m.start(1), m.start(1) + len(val), "BANK_ACCOUNT", val))

    for m in _ADDRESS_CTX_RE.finditer(text):
        spans.append(_Span(m.start(), m.end(), "ADDRESS", m.group(0)))

    for regex in (_NAME_LABELED_RE, _NAME_HONORIFIC_RE, _NAME_IAM_RE):
        for m in regex.finditer(text):
            trimmed = _trim_name_candidate(m.group(1))
            if len(trimmed) >= 2:
                start = m.start(1)
                spans.append(_Span(start, start + len(trimmed), "NAME", trimmed))

    # Resolve overlaps deterministically: higher priority first, then earliest start.
    ordered = sorted(spans, key=lambda s: (-s.priority[0], -s.priority[1], s.start))
    accepted: list[_Span] = []
    for candidate in ordered:
        if any(not (candidate.end <= kept.start or candidate.start >= kept.end) for kept in accepted):
            continue
        accepted.append(candidate)

    return sorted(accepted, key=lambda s: s.start)


class PIIShield:
    """Zero-knowledge PII detector, deterministic session tokenizer, and ephemeral vault."""

    def __init__(
        self,
        store: VaultStore | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._store = store or get_vault_store(self._settings)

    def _vault_key(self, session_id: str) -> str:
        return f"pii:session:{session_id}"

    def redact(self, text: str, session_id: str | None = None) -> ShieldResult:
        sid = session_id or uuid.uuid4().hex
        normalized = _normalize_input(text)
        spans = _find_spans(normalized)

        existing_map = self._store.get_json(self._vault_key(sid)) or {}
        reverse_map = {raw: tok for tok, raw in existing_map.items()}
        counters: dict[str, int] = {}
        for tok in existing_map:
            match = re.match(r"^\[([A-Z_]+)_(\d+)\]$", tok)
            if match:
                cat, idx = match.group(1), int(match.group(2))
                counters[cat] = max(counters.get(cat, 0), idx)

        sanitized_parts: list[str] = []
        masked_parts: list[str] = []
        cursor = 0
        seen_tokens: dict[str, TokenMetadata] = {}

        for span in spans:
            sanitized_parts.append(normalized[cursor : span.start])
            masked_parts.append(normalized[cursor : span.start])

            token = reverse_map.get(span.value)
            if not token:
                next_idx = counters.get(span.category, 0) + 1
                counters[span.category] = next_idx
                token = f"[{span.category}_{next_idx}]"
                existing_map[token] = span.value
                reverse_map[span.value] = token

            masked = _mask_value(span.category, span.value)
            sanitized_parts.append(token)
            masked_parts.append(masked)

            if token not in seen_tokens:
                seen_tokens[token] = TokenMetadata(
                    token=token,
                    category=span.category,
                    masked_preview=masked,
                )
            cursor = span.end

        sanitized_parts.append(normalized[cursor:])
        masked_parts.append(normalized[cursor:])

        if existing_map:
            self._store.set_json(
                self._vault_key(sid),
                existing_map,
                self._settings.civicbridge_pii_ttl_seconds,
            )

        return ShieldResult(
            session_id=sid,
            sanitized_text="".join(sanitized_parts),
            original_masked_preview="".join(masked_parts),
            redacted_count=len(spans),
            tokens=list(seen_tokens.values()),
            vault_backend=self._store.backend_name,
            ttl_seconds=self._settings.civicbridge_pii_ttl_seconds,
        )

    def rehydrate(self, session_id: str, text: str) -> str:
        mapping = self._store.get_json(self._vault_key(session_id))
        if not mapping:
            return text
        output = text
        for token, raw_value in mapping.items():
            output = output.replace(token, raw_value)
        return output

    def get_vault_snapshot(self, session_id: str) -> dict[str, str]:
        """Returns masked-only vault state suitable for UI inspection without exposing raw PII."""
        mapping = self._store.get_json(self._vault_key(session_id)) or {}
        snapshot: dict[str, str] = {}
        for token, raw_value in mapping.items():
            match = re.match(r"^\[([A-Z_]+)_\d+\]$", token)
            category = match.group(1) if match else "PII"
            snapshot[token] = _mask_value(category, raw_value)
        return snapshot

    def get_rehydration_fields(self, session_id: str) -> dict[str, str]:
        """Returns structured fields for in-memory PDF generation; never log or serialize externally."""
        mapping = self._store.get_json(self._vault_key(session_id)) or {}
        return {
            "name": mapping.get("[NAME_1]", ""),
            "cnic": mapping.get("[CNIC_1]", ""),
            "phone": mapping.get("[PHONE_1]", ""),
        }

    def purge(self, session_id: str) -> None:
        self._store.delete(self._vault_key(session_id))
