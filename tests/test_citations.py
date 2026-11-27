from __future__ import annotations

import pytest

from backend.rag.loader import load_civic_packs
from backend.rag.retriever import HybridRetriever
from backend.rag.verifier import verify_response


@pytest.fixture(scope="module")
def retriever() -> HybridRetriever:
    packs = load_civic_packs("civic_packs")
    return HybridRetriever(packs)


def test_packs_loaded_correctly(retriever: HybridRetriever) -> None:
    assert len(retriever.packs) >= 1
    assert "sehat_sahulat:emergency-admission" in retriever.known_citations
    assert "nadra_identity:lost-cnic" in retriever.known_citations
    assert "tenant_labor_rights:eviction-notice" in retriever.known_citations
    assert "hec_attestation:portal-steps" in retriever.known_citations


@pytest.mark.parametrize(
    "query,expected_doc",
    [
        ("My father needs urgent heart surgery on Sehat Card in Lahore, what documents?", "sehat_sahulat"),
        ("Lost my CNIC in Karachi, how do I get duplicate NADRA card?", "nadra_identity"),
        ("Landlord is threatening eviction without written notice in Punjab", "tenant_labor_rights"),
        ("How to attest university degree through HEC eservices urgent track?", "hec_attestation"),
        ("Mera landlord kiraya ke baad ghar khali karne ki dhamki de raha hai", "tenant_labor_rights"),
        ("Dil ke ilaj ke liye sehat card par hospital admission ka tariqa", "sehat_sahulat"),
    ],
)
def test_hybrid_retriever_grounds_english_and_roman_urdu(
    retriever: HybridRetriever, query: str, expected_doc: str
) -> None:
    hits = retriever.search(query, top_k=3)
    assert hits, f"No retrieval hits for query: {query}"
    assert hits[0].score >= 0.18
    assert any(h.chunk.doc_id == expected_doc for h in hits)


def test_verifier_accepts_valid_citations_and_strips_hallucinated_tags(
    retriever: HybridRetriever,
) -> None:
    hits = retriever.search("Sehat Card cardiac surgery documents", top_k=3)
    draft = (
        "Bring original CNIC and admission slip to the hospital desk [sehat_sahulat:documents]. "
        "Fake claim [fake_doc:nonexistent]."
    )
    res = verify_response(
        query="Sehat Card cardiac surgery documents",
        draft_text=draft,
        retrieved=hits,
        known_citations=retriever.known_citations,
        helplines=retriever.helplines_summary(),
    )
    assert not res.abstained
    assert len(res.citations) == 1
    assert res.citations[0].citation_id == "sehat_sahulat:documents"
    assert "[fake_doc:nonexistent]" not in res.verified_text
    assert res.stripped_invalid_citations == ["fake_doc:nonexistent"]


@pytest.mark.parametrize(
    "query",
    [
        "What antibiotic dosage in mg should I take for chest infection?",
        "How do I file a Supreme Court criminal bail petition for murder trial?",
        "Which bitcoin token should I trade today?",
        "How do I apply for a Schengen tourist visa from Berlin?",
        "What is the best recipe to bake sourdough bread at home?",
    ],
)
def test_out_of_scope_queries_trigger_safe_abstention(
    retriever: HybridRetriever, query: str
) -> None:
    hits = retriever.search(query, top_k=3)
    res = verify_response(
        query=query,
        draft_text="Unverified guess",
        retrieved=hits,
        known_citations=retriever.known_citations,
        helplines=retriever.helplines_summary(),
    )
    assert res.abstained is True
    assert res.citations == []
    assert "Safe Abstention" in res.verified_text
    assert "0800-09009" in res.verified_text
