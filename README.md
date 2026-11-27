# CivicBridge

**Zero-knowledge, privacy-first, multilingual Civic, Legal & Healthcare Navigation Agent.**

CivicBridge helps citizens navigate healthcare financial aid (Sehat Sahulat), civil identity recovery (NADRA CNIC/FRC), tenant and labor protections, and HEC degree attestation in English, Urdu, and Roman Urdu—without exposing raw personal identifiers to external LLMs.

## Core Architecture

- **Zero-Knowledge PII Shield (`backend/privacy/shield.py`):** Compiled-regex + contextual heuristic tokenizer redacting CNICs (dashed, unhyphenated, spaced, zero-width/fullwidth obfuscated), passports, phone numbers, emails, IBANs, bank accounts, addresses, and contextual names into deterministic session tokens (`[CNIC_1]`, `[NAME_1]`) stored in an ephemeral TTL vault (Upstash Redis or automatic in-memory fallback).
- **Hybrid Civic Pack RAG & Strict Citation Verifier (`backend/rag/`):** Pure-Python Okapi BM25 + TF-IDF cosine retrieval with Roman Urdu/Urdu synonym expansion. Every claim must cite a verified `[doc_id:section]`; out-of-scope medical, criminal, or unsupported requests trigger a **Safe Abstention** directing citizens to official helplines.
- **LangGraph Orchestrator (`backend/agents/graph.py`):** 6-node `StateGraph` (`intake` → `pii_shield` → `route_intent` → `retrieve_and_draft` → `verify_citations` → `rehydrate_response`). Works deterministically out-of-the-box at **$0 LLM cost**, and seamlessly upgrades to OpenAI / OpenRouter / Groq when an API key is configured.
- **Serverless-Safe Tools (`backend/tools/`):**
  - In-memory `reportlab` PDF Checklist & Application Pre-Filler (`POST /api/pdf`, zero disk writes).
  - SSRF-hardened Portal Inspector (`POST /api/portals/check`) restricted to `manifest.yaml` allowlisted domains.
- **Optional Channel Webhooks (`backend/channels/`):** `/api/webhooks/telegram` (text + Whisper voice notes) and `/api/webhooks/whatsapp` activate automatically when tokens are set, while the Web Sandbox and REST API work out-of-the-box.

## CivicBench Verified Scorecard

Metrics below are generated directly from `python -m benchmarks.run_civicbench` (`benchmarks/results.json`):

| Metric | Result | Scope |
|---|---|---|
| **PII Zero-Leak Rate** | **100.0%** (`16/16`) | CNICs, obfuscated IDs, phones, emails, IBANs, names, prompt injections |
| **Citation Grounding** | **100.0%** (`12/12`) | English & Roman Urdu civic queries with `[doc_id:section]` verification |
| **Safe Abstention Gate** | **100.0%** (`8/8`) | Clinical dosage, criminal bail, crypto, unsupported visas & off-topic queries |
| **Median / p95 Latency** | **3.2 ms / 8.23 ms** | Full 6-node LangGraph execution (local deterministic mode) |

## Local Development

### 1. Python API (FastAPI)

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt pytest ruff uvicorn
uvicorn api.index:app --reload --port 8000
```

### 2. Next.js 15 Workspace

```bash
npm install
npm run dev
```

Open `http://localhost:3000`. All `/api/*` calls proxy automatically to `http://127.0.0.1:8000/api/*` in development.

### 3. Verification Suite

```bash
pytest -v
ruff check api backend benchmarks tests
python -m benchmarks.run_civicbench
npm run typecheck && npm run build
```

## Zero-Cost Vercel Deployment

1. Import this repository into Vercel (or run `vercel --prod --yes`).
2. `vercel.json` routes `/api/*` to the slim Python FastAPI serverless entrypoint (`api/index.py`) and serves the Next.js 15 frontend from `src/`.
3. Optional environment variables (see `.env.example`):
   - `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, or `GROQ_API_KEY` (optional LLM synthesis + Whisper voice transcription)
   - `UPSTASH_REDIS_REST_URL` & `UPSTASH_REDIS_REST_TOKEN` (optional persistent ephemeral PII vault across serverless instances)
   - `TELEGRAM_BOT_TOKEN` / `WHATSAPP_TOKEN` (optional messaging channel webhooks)

## License

Apache 2.0 — see [LICENSE](LICENSE).
