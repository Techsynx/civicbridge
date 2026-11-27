from __future__ import annotations

import re
import time
import uuid
from typing import Any, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph

from backend.core.config import Settings, get_settings
from backend.privacy.shield import PIIShield, ShieldResult
from backend.rag.loader import CivicPack, load_civic_packs
from backend.rag.retriever import HybridRetriever, RetrievedChunk
from backend.rag.verifier import VerificationResult, verify_response

_URDU_SCRIPT_RE = re.compile(r"[\u0600-\u06FF]")
_ROMAN_URDU_HINT_RE = re.compile(
    r"(?i)\b(mera|meri|mujhe|kya|kaise|ilaj|kiraya|makaan|shanakhti|tasdeeq|dhamki|tankhwa|mazdoor|hai|hain|chahiye|batao)\b"
)


class AgentState(TypedDict, total=False):
    session_id: str
    raw_query: str
    language: str
    intent: str
    sanitized_query: str
    shield_inspector: dict[str, Any]
    retrieved_chunks: list[RetrievedChunk]
    llm_prompt: str
    llm_mode: str
    draft_answer: str
    verification: VerificationResult
    final_answer: str
    node_traces: list[dict[str, Any]]


def _detect_language(text: str) -> str:
    if _URDU_SCRIPT_RE.search(text):
        return "ur"
    if _ROMAN_URDU_HINT_RE.search(text):
        return "roman-ur"
    return "en"


def _classify_intent(sanitized_text: str) -> str:
    lowered = sanitized_text.lower()
    if any(w in lowered for w in ("sehat", "hospital", "surgery", "heart", "dil", "ilaj", "medical", "dialysis", "b-form")):
        return "healthcare"
    if any(w in lowered for w in ("nadra", "cnic", "frc", "shanakhti", "lost id", "gum", "duplicate")):
        return "identity"
    if any(w in lowered for w in ("landlord", "tenant", "rent", "kiraya", "eviction", "salary", "wage", "tankhwa", "labor", "labour", "mazdoor")):
        return "legal"
    if any(w in lowered for w in ("hec", "degree", "transcript", "attestation", "tasdeeq", "eservices", "ibcc")):
        return "education"
    return "general"


def _build_llm_prompt(sanitized_query: str, retrieved: list[RetrievedChunk], language: str) -> str:
    context_blocks = []
    for item in retrieved:
        c = item.chunk
        context_blocks.append(
            f"SOURCE [{c.citation_id}] ({c.doc_title} — {c.title}, score={item.score:.2f}):\n{c.content}"
        )
    context_text = "\n\n".join(context_blocks) if context_blocks else "NO VERIFIED SOURCES FOUND."
    return (
        "You are CivicBridge, a privacy-first civic, healthcare, and legal navigation advocate.\n"
        "RULES:\n"
        "1. Answer ONLY using the verified SOURCE blocks below.\n"
        "2. Every factual claim MUST end with its exact citation tag [doc_id:section].\n"
        "3. Preserve any redacted session tokens like [CNIC_1] or [NAME_1] verbatim if referencing user details.\n"
        "4. If the sources do not cover the question, respond with: INSUFFICIENT_SOURCES.\n"
        f"5. User language detected: {language}.\n\n"
        f"VERIFIED SOURCES:\n{context_text}\n\n"
        f"SANITIZED CITIZEN QUERY:\n{sanitized_query}"
    )


def _deterministic_grounded_draft(
    sanitized_query: str,
    retrieved: list[RetrievedChunk],
    language: str,
) -> str:
    if not retrieved:
        return ""

    top = retrieved[:3]
    lines: list[str] = []
    if language == "roman-ur":
        lines.append("**Verified Rahnumai (Citizen Action Guide):**")
    else:
        lines.append("**Verified Citizen Guidance & Required Steps:**")

    # Include any redacted user tokens gently at top so rehydration personalizes the checklist.
    user_tokens = re.findall(r"\[(?:NAME|CNIC|PHONE|PASSPORT)_\d+\]", sanitized_query)
    if user_tokens:
        lines.append(f"- **Case Reference Details:** {', '.join(dict.fromkeys(user_tokens))} [{top[0].chunk.citation_id}]")

    for item in top:
        chunk = item.chunk
        sentences = [
            s.strip().lstrip("-•1234567890. ").strip()
            for s in re.split(r"(?<=[.!?])\s+|\n+", chunk.content)
            if len(s.strip()) > 20
        ]
        summary_points = sentences[:2] if sentences else [chunk.content[:240]]
        joined = " ".join(summary_points)
        lines.append(f"- **{chunk.title}:** {joined} [{chunk.citation_id}]")

    return "\n".join(lines)


class CivicBridgeAgent:
    """LangGraph-orchestrated privacy-first civic navigation agent."""

    def __init__(
        self,
        settings: Settings | None = None,
        packs: list[CivicPack] | None = None,
        shield: PIIShield | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.packs = packs if packs is not None else load_civic_packs(self.settings.civic_packs_dir)
        self.retriever = HybridRetriever(self.packs, database_url=self.settings.database_url)
        self.shield = shield or PIIShield(settings=self.settings)
        self.graph = self._compile_graph()

    def _compile_graph(self):
        builder = StateGraph(AgentState)
        builder.add_node("intake", self._node_intake)
        builder.add_node("pii_shield", self._node_pii_shield)
        builder.add_node("route_intent", self._node_route_intent)
        builder.add_node("retrieve_and_draft", self._node_retrieve_and_draft)
        builder.add_node("verify_citations", self._node_verify_citations)
        builder.add_node("rehydrate_response", self._node_rehydrate_response)

        builder.add_edge(START, "intake")
        builder.add_edge("intake", "pii_shield")
        builder.add_edge("pii_shield", "route_intent")
        builder.add_edge("route_intent", "retrieve_and_draft")
        builder.add_edge("retrieve_and_draft", "verify_citations")
        builder.add_edge("verify_citations", "rehydrate_response")
        builder.add_edge("rehydrate_response", END)
        return builder.compile()

    def _record_trace(
        self, state: AgentState, node: str, started: float, detail: str
    ) -> list[dict[str, Any]]:
        traces = list(state.get("node_traces") or [])
        traces.append(
            {
                "node": node,
                "latency_ms": round((time.perf_counter() - started) * 1000.0, 2),
                "detail": detail,
            }
        )
        return traces

    def _node_intake(self, state: AgentState) -> dict[str, Any]:
        started = time.perf_counter()
        raw_query = state["raw_query"].strip()
        session_id = state.get("session_id") or uuid.uuid4().hex
        language = _detect_language(raw_query)
        return {
            "session_id": session_id,
            "raw_query": raw_query,
            "language": language,
            "node_traces": self._record_trace(state, "intake", started, f"lang={language}"),
        }

    def _node_pii_shield(self, state: AgentState) -> dict[str, Any]:
        started = time.perf_counter()
        result: ShieldResult = self.shield.redact(
            state["raw_query"], session_id=state["session_id"]
        )
        inspector = result.to_inspector_dict()
        inspector["vault_snapshot"] = self.shield.get_vault_snapshot(state["session_id"])
        return {
            "sanitized_query": result.sanitized_text,
            "shield_inspector": inspector,
            "node_traces": self._record_trace(
                state,
                "pii_shield",
                started,
                f"redacted={result.redacted_count}, vault={result.vault_backend}",
            ),
        }

    def _node_route_intent(self, state: AgentState) -> dict[str, Any]:
        started = time.perf_counter()
        intent = _classify_intent(state["sanitized_query"])
        return {
            "intent": intent,
            "node_traces": self._record_trace(state, "route_intent", started, f"intent={intent}"),
        }

    def _call_external_llm(self, prompt: str) -> str | None:
        cfg = self.settings.resolved_llm_config
        if not cfg:
            return None
        _, base_url, model = cfg
        keys_pool = self.settings.groq_keys if "groq" in base_url else [cfg[0]]

        for api_key in keys_pool:
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(
                        f"{base_url}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": model,
                            "temperature": 0.1,
                            "messages": [
                                {
                                    "role": "system",
                                    "content": "Follow all citation and privacy token rules strictly.",
                                },
                                {"role": "user", "content": prompt},
                            ],
                        },
                    )
                    if resp.status_code == 429:
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    return str(data["choices"][0]["message"]["content"]).strip()
            except (httpx.HTTPError, KeyError, IndexError, ValueError):
                continue
        return None

    def _node_retrieve_and_draft(self, state: AgentState) -> dict[str, Any]:
        started = time.perf_counter()
        sanitized = state["sanitized_query"]
        language = state.get("language", "en")
        retrieved = self.retriever.search(sanitized, top_k=4)
        llm_prompt = _build_llm_prompt(sanitized, retrieved, language)

        llm_reply = self._call_external_llm(llm_prompt)
        if llm_reply and "INSUFFICIENT_SOURCES" not in llm_reply:
            draft = llm_reply
            mode = "external_api"
        else:
            draft = _deterministic_grounded_draft(sanitized, retrieved, language)
            mode = "deterministic_grounded"

        top_score = retrieved[0].score if retrieved else 0.0
        return {
            "retrieved_chunks": retrieved,
            "llm_prompt": llm_prompt,
            "llm_mode": mode,
            "draft_answer": draft,
            "node_traces": self._record_trace(
                state,
                "retrieve_and_draft",
                started,
                f"hits={len(retrieved)}, top={top_score:.2f}, mode={mode}",
            ),
        }

    def _node_verify_citations(self, state: AgentState) -> dict[str, Any]:
        started = time.perf_counter()
        verification = verify_response(
            query=state["sanitized_query"],
            draft_text=state.get("draft_answer", ""),
            retrieved=state.get("retrieved_chunks") or [],
            known_citations=self.retriever.known_citations,
            helplines=self.retriever.helplines_summary(),
            min_score=self.settings.civicbridge_min_citation_score,
        )
        return {
            "verification": verification,
            "node_traces": self._record_trace(
                state,
                "verify_citations",
                started,
                f"abstained={verification.abstained}, citations={len(verification.citations)}",
            ),
        }

    def _node_rehydrate_response(self, state: AgentState) -> dict[str, Any]:
        started = time.perf_counter()
        verification = state["verification"]
        final_answer = self.shield.rehydrate(state["session_id"], verification.verified_text)
        return {
            "final_answer": final_answer,
            "node_traces": self._record_trace(
                state,
                "rehydrate_response",
                started,
                "rehydrated=true" if not verification.abstained else "abstention_passthrough",
            ),
        }

    def run(self, query: str, session_id: str | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        final_state = self.graph.invoke(
            {"raw_query": query, "session_id": session_id or uuid.uuid4().hex}
        )
        total_ms = round((time.perf_counter() - started) * 1000.0, 2)
        verification: VerificationResult = final_state["verification"]
        retrieved: list[RetrievedChunk] = final_state.get("retrieved_chunks") or []

        return {
            "session_id": final_state["session_id"],
            "language": final_state["language"],
            "intent": final_state["intent"],
            "answer": final_state["final_answer"],
            "abstained": verification.abstained,
            "abstention_reason": verification.abstention_reason,
            "citations": [
                {
                    "citation_id": c.citation_id,
                    "doc_id": c.doc_id,
                    "section": c.section,
                    "title": c.title,
                    "doc_title": c.doc_title,
                    "excerpt": c.excerpt,
                    "score": c.score,
                }
                for c in verification.citations
            ],
            "inspector": {
                **final_state["shield_inspector"],
                "llm_mode": final_state["llm_mode"],
                "llm_prompt": final_state["llm_prompt"],
                "total_latency_ms": total_ms,
                "top_retrieval_score": verification.top_score,
                "stripped_invalid_citations": verification.stripped_invalid_citations,
                "node_traces": final_state["node_traces"],
                "retrieved_excerpts": [
                    {
                        "citation_id": r.chunk.citation_id,
                        "title": r.chunk.title,
                        "score": r.score,
                        "bm25_score": r.bm25_score,
                        "cosine_score": r.cosine_score,
                        "content": r.chunk.content,
                    }
                    for r in retrieved
                ],
            },
        }
