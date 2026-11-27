# Security Policy

## Zero-Knowledge PII Boundary

CivicBridge processes sensitive citizen identifiers (CNICs, phone numbers, passports, IBANs, addresses, and contextual person names) through `backend/privacy/shield.py` **before** any downstream retrieval or LLM inference occurs:

- Raw PII is never included in LLM prompts, inspector payloads, logs, or benchmark artifacts.
- Session token mappings (`[CNIC_1]`, `[PHONE_1]`, `[NAME_1]`) are stored solely in an ephemeral TTL vault (`UpstashRedisStore` or `InMemoryTTLStore`).
- Generated PDF checklists are streamed directly from memory (`io.BytesIO`) with `Cache-Control: no-store` and zero server disk persistence.

## SSRF Hardening

`backend/tools/portal_checker.py` enforces strict domain allowlisting from `civic_packs/*/manifest.yaml` and blocks private, loopback, link-local (`169.254.169.254`), non-HTTP schemes, embedded credentials, and unsafe redirects.

## Reporting a Vulnerability

Please do not open public GitHub issues for security vulnerabilities or PII bypass vectors. Report findings privately to the repository maintainers with reproducible inputs so a regression test can be added to `tests/test_shield.py` or `tests/test_security.py`.
