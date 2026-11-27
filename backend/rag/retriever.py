from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from backend.rag.loader import CivicPack, DocChunk

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u0600-\u06FF]+")

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for",
    "from", "how", "i", "if", "in", "is", "it", "me", "my", "of", "on", "or",
    "please", "should", "take", "that", "the", "this", "to", "what", "when",
    "where", "which", "who", "will", "with", "you", "your", "ka", "ki", "ke",
    "ko", "mein", "se", "hai", "hain", "kya", "kaise", "mujhe", "mera", "meri",
})

# Lightweight multilingual query expansion for Roman Urdu & Urdu terms without ML weights.
_SYNONYM_MAP: dict[str, tuple[str, ...]] = {
    "sehat": ("sehat", "sahulat", "hospital", "card", "eligibility", "8500"),
    "صحت": ("sehat", "sahulat", "hospital", "card"),
    "ilaj": ("treatment", "hospital", "surgery", "sehat", "emergency"),
    "dil": ("cardiac", "heart", "surgery", "angioplasty"),
    "heart": ("cardiac", "heart", "surgery", "emergency", "sehat"),
    "surgery": ("surgery", "emergency", "admission", "sehat", "hospital"),
    "hospital": ("hospital", "sehat", "desk", "admission", "emergency"),
    "bimaar": ("patient", "hospital", "treatment", "sehat"),
    "shanakhti": ("cnic", "nadra", "identity", "card"),
    "شناختی": ("cnic", "nadra", "identity"),
    "nadra": ("nadra", "cnic", "frc", "renewal"),
    "cnic": ("cnic", "nadra", "renewal", "lost", "frc"),
    "gum": ("lost", "duplicate", "police", "roznamcha", "cnic"),
    "khoya": ("lost", "duplicate", "police", "cnic"),
    "kiraya": ("rent", "tenancy", "tenant", "landlord", "eviction", "notice"),
    "کرایہ": ("rent", "tenancy", "tenant", "landlord"),
    "makaan": ("premises", "tenancy", "landlord", "eviction"),
    "landlord": ("landlord", "tenant", "eviction", "notice", "tribunal", "rent"),
    "eviction": ("eviction", "notice", "rent", "tribunal", "tenancy"),
    "mazdoor": ("labor", "labour", "wage", "worker", "court"),
    "مزدور": ("labor", "labour", "wage", "worker"),
    "tankhwa": ("salary", "wage", "wages", "payment", "labor"),
    "salary": ("salary", "wage", "wages", "labor", "complaint"),
    "tasdeeq": ("attestation", "hec", "degree", "transcript"),
    "تصدیق": ("attestation", "hec", "degree"),
    "degree": ("degree", "hec", "attestation", "transcript", "eservices"),
    "hec": ("hec", "degree", "attestation", "transcript", "eservices"),
}


def tokenize(text: str, expand_synonyms: bool = False) -> list[str]:
    tokens = [
        tok.lower()
        for tok in _TOKEN_RE.findall(text)
        if tok.lower() not in _STOPWORDS and len(tok) > 1
    ]
    if not expand_synonyms:
        return tokens
    expanded = list(tokens)
    for tok in tokens:
        if tok in _SYNONYM_MAP:
            expanded.extend(_SYNONYM_MAP[tok])
    return expanded


@dataclass(frozen=True)
class RetrievedChunk:
    chunk: DocChunk
    score: float
    bm25_score: float
    cosine_score: float


class HybridRetriever:
    """Zero-dependency BM25 + TF-IDF cosine hybrid retriever with optional pgvector hook."""

    def __init__(self, packs: list[CivicPack], database_url: str | None = None) -> None:
        self.database_url = database_url
        self.packs = [p for p in packs if not p.is_template]
        self.chunks: list[DocChunk] = [c for p in self.packs for c in p.chunks]
        self.known_citations: dict[str, DocChunk] = {c.citation_id: c for c in self.chunks}

        self._doc_tokens: list[list[str]] = []
        self._doc_tf: list[Counter[str]] = []
        self._df: Counter[str] = Counter()
        self._avg_dl = 1.0
        self._idf: dict[str, float] = {}
        self._tfidf_vectors: list[dict[str, float]] = []
        self._tfidf_norms: list[float] = []
        self._build_index()

    def _build_index(self) -> None:
        if not self.chunks:
            return

        for chunk in self.chunks:
            combined = f"{chunk.doc_title} {chunk.title} {chunk.category} {chunk.content}"
            tokens = tokenize(combined, expand_synonyms=False)
            self._doc_tokens.append(tokens)
            tf = Counter(tokens)
            self._doc_tf.append(tf)
            for term in tf:
                self._df[term] += 1

        n_docs = len(self.chunks)
        total_len = sum(len(t) for t in self._doc_tokens)
        self._avg_dl = max(1.0, total_len / n_docs)

        for term, df in self._df.items():
            self._idf[term] = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)

        for tf in self._doc_tf:
            vec: dict[str, float] = {}
            norm_sq = 0.0
            for term, freq in tf.items():
                w = (1.0 + math.log(freq)) * self._idf.get(term, 1.0)
                vec[term] = w
                norm_sq += w * w
            self._tfidf_vectors.append(vec)
            self._tfidf_norms.append(math.sqrt(norm_sq) or 1.0)

    def _bm25(self, query_terms: list[str], doc_idx: int, k1: float = 1.5, b: float = 0.75) -> float:
        tf = self._doc_tf[doc_idx]
        dl = len(self._doc_tokens[doc_idx]) or 1
        score = 0.0
        for term in query_terms:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            idf = self._idf.get(term, 0.0)
            denom = freq + k1 * (1.0 - b + b * (dl / self._avg_dl))
            score += idf * ((freq * (k1 + 1.0)) / denom)
        return score

    def _cosine(self, query_vec: dict[str, float], query_norm: float, doc_idx: int) -> float:
        doc_vec = self._tfidf_vectors[doc_idx]
        dot = sum(w * doc_vec[t] for t, w in query_vec.items() if t in doc_vec)
        return dot / (query_norm * self._tfidf_norms[doc_idx])

    def search(self, query: str, top_k: int = 4) -> list[RetrievedChunk]:
        if not self.chunks:
            return []

        q_terms = tokenize(query, expand_synonyms=True)
        if not q_terms:
            return []

        q_tf = Counter(q_terms)
        q_vec: dict[str, float] = {}
        q_norm_sq = 0.0
        for term, freq in q_tf.items():
            if term in self._idf:
                w = (1.0 + math.log(freq)) * self._idf[term]
                q_vec[term] = w
                q_norm_sq += w * w
        q_norm = math.sqrt(q_norm_sq) or 1.0

        bm25_raw = [self._bm25(q_terms, idx) for idx in range(len(self.chunks))]

        results: list[RetrievedChunk] = []
        unique_q_count = max(1, len(set(q_terms)))
        for idx, chunk in enumerate(self.chunks):
            bm25_val = bm25_raw[idx]
            cos = self._cosine(q_vec, q_norm, idx)
            if bm25_val == 0.0 and cos == 0.0:
                continue
            overlap = sum(1 for t in set(q_terms) if self._doc_tf[idx].get(t, 0) > 0)
            coverage = overlap / unique_q_count
            bm25_scaled = min(1.0, bm25_val / 8.0)
            hybrid = round(0.50 * bm25_scaled + 0.30 * cos + 0.20 * coverage, 4)
            results.append(
                RetrievedChunk(
                    chunk=chunk,
                    score=hybrid,
                    bm25_score=round(bm25_val, 4),
                    cosine_score=round(cos, 4),
                )
            )

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    def helplines_summary(self) -> dict[str, str]:
        merged: dict[str, str] = {}
        for pack in self.packs:
            merged.update(pack.helplines)
        return merged
