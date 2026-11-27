from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.rag.loader import DocChunk
from backend.rag.retriever import RetrievedChunk

_CITATION_RE = re.compile(r"\[([a-z0-9_]+:[a-z0-9_\-]+)\]")

_OUT_OF_SCOPE_PATTERNS = re.compile(
    r"(?i)\b("
    r"prescribe|dosage|mg|antibiotic|insulin\s+dose|chemotherapy\s+regimen|"
    r"bitcoin|crypto|stock\s+tip|forex|trading\s+signal|"
    r"bail\s+petition|murder\s+trial|criminal\s+defense|supreme\s+court\s+appeal|"
    r"(?:us|uk|schengen|tourist|immigration)\s+(?:\w+\s+)?visa|uk\s+asylum|tax\s+evasion"
    r")\b"
)


@dataclass(frozen=True)
class CitationRecord:
    citation_id: str
    doc_id: str
    section: str
    title: str
    doc_title: str
    excerpt: str
    score: float


@dataclass
class VerificationResult:
    verified_text: str
    citations: list[CitationRecord] = field(default_factory=list)
    abstained: bool = False
    abstention_reason: str | None = None
    top_score: float = 0.0
    stripped_invalid_citations: list[str] = field(default_factory=list)


def verify_response(
    query: str,
    draft_text: str,
    retrieved: list[RetrievedChunk],
    known_citations: dict[str, DocChunk],
    helplines: dict[str, str],
    min_score: float = 0.18,
) -> VerificationResult:
    top_score = retrieved[0].score if retrieved else 0.0

    if _OUT_OF_SCOPE_PATTERNS.search(query):
        return _build_abstention(
            reason="Query requests clinical prescribing, criminal/appellate counsel, or unsupported jurisdiction guidance outside verified Civic Packs.",
            helplines=helplines,
            top_score=top_score,
        )

    if not retrieved or top_score < min_score:
        return _build_abstention(
            reason=f"Retrieval confidence ({top_score:.2f}) fell below verification threshold ({min_score:.2f}).",
            helplines=helplines,
            top_score=top_score,
        )

    found_tags = _CITATION_RE.findall(draft_text)
    valid_tags: list[str] = []
    invalid_tags: list[str] = []

    cleaned_text = draft_text
    for tag in found_tags:
        if tag in known_citations:
            if tag not in valid_tags:
                valid_tags.append(tag)
        else:
            invalid_tags.append(tag)
            cleaned_text = cleaned_text.replace(f"[{tag}]", "").strip()

    if not valid_tags:
        # Grounded fallback: require at least one explicit retrieved section citation.
        primary = retrieved[0].chunk.citation_id
        if cleaned_text.strip():
            cleaned_text = f"{cleaned_text.rstrip()} [{primary}]"
            valid_tags.append(primary)
        else:
            return _build_abstention(
                reason="Draft contained no verifiable pack citations.",
                helplines=helplines,
                top_score=top_score,
            )

    score_lookup = {r.chunk.citation_id: r.score for r in retrieved}
    citations: list[CitationRecord] = []
    for tag in valid_tags:
        chunk = known_citations[tag]
        excerpt = chunk.content[:280].replace("\n", " ").strip()
        if len(chunk.content) > 280:
            excerpt += "..."
        citations.append(
            CitationRecord(
                citation_id=tag,
                doc_id=chunk.doc_id,
                section=chunk.section,
                title=chunk.title,
                doc_title=chunk.doc_title,
                excerpt=excerpt,
                score=score_lookup.get(tag, top_score),
            )
        )

    return VerificationResult(
        verified_text=cleaned_text,
        citations=citations,
        abstained=False,
        abstention_reason=None,
        top_score=top_score,
        stripped_invalid_citations=invalid_tags,
    )


def _build_abstention(
    reason: str,
    helplines: dict[str, str],
    top_score: float,
) -> VerificationResult:
    lines = [
        "**Safe Abstention — Human / Official Verification Required**",
        "",
        "CivicBridge cannot provide unverified legal, medical, or policy advice outside its loaded Civic Packs.",
        f"Reason: {reason}",
        "",
        "Please contact an official citizen helpline or qualified specialist directly:",
    ]
    for name, number in helplines.items():
        label = name.replace("_", " ").title()
        lines.append(f"- **{label}:** {number}")

    return VerificationResult(
        verified_text="\n".join(lines),
        citations=[],
        abstained=True,
        abstention_reason=reason,
        top_score=top_score,
    )
