"""TF-IDF weighting with cosine similarity: the baseline ranker.

WEIGHTING SCHEME
----------------
Documents use logarithmic term frequency with cosine normalisation; queries use
the same damping with IDF applied. In the SMART notation this is roughly lnc.ltc
-- the conventional baseline, and the one Salton and Buckley argue for.

WHY log term frequency rather than raw counts: relevance is not linear in
occurrence. A title containing a term five times is not five times as relevant as
one containing it once, and raw counts let a single repetitive document dominate.

WHY cosine normalisation: without it, longer documents accumulate weight simply
by being longer. Normalising by the vector's length removes that, at the cost of
the opposite bias -- a long document that genuinely covers many topics is
penalised for the topics the query did not ask about.

FIELD WEIGHTING
---------------
Per-field cosine similarities are combined linearly using the weights in
`config.yaml`. This is a deliberate, and stated, departure from a single-vector
model: it is *not* BM25F-style weighting, and the report should not claim it is.
A term matching the title outranks the same term matching the author list
because a title states what the work is about while an author name is an
identifier that happens to be a word.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from indexer.inverted_index import FIELD_NAMES, InvertedIndex

from .query import ParsedQuery

__all__ = ["TfidfRanker"]


@dataclass
class TfidfRanker:
    index: InvertedIndex
    field_weights: dict[str, float]
    name: str = "tfidf"

    def idf(self, term: str) -> float:
        """Smoothed inverse document frequency over the whole collection.

        The +1 inside the logarithm prevents a term present in every document
        from producing a weight of exactly zero, which would silently discard it
        from the query vector rather than merely making it uninformative.
        """
        n = max(self.index.document_count, 1)
        df = len(self.index.documents_containing(term))
        return math.log((n + 1) / (df + 1)) + 1.0

    def _document_norm(self, doc_id: str, field_name: str) -> float:
        """Euclidean length of a document's weighted vector in one field.

        Recomputed rather than cached: at this corpus size the cost is trivial,
        and a cached norm that goes stale after an incremental update is a much
        worse problem than a slow query.
        """
        total = 0.0
        postings = self.index.fields[field_name]
        for term, entry in postings.items():
            posting = entry.postings.get(doc_id)
            if posting is not None:
                weight = (1.0 + math.log(posting.term_frequency)) * self.idf(term)
                total += weight * weight
        return math.sqrt(total)

    def score(self, query: ParsedQuery, candidates: set[str]) -> dict[str, float]:
        terms = query.all_terms
        if not terms or not candidates:
            return {}

        query_weights: dict[str, float] = {}
        for term in terms:
            query_weights[term] = query_weights.get(term, 0.0) + 1.0
        for term, raw in query_weights.items():
            query_weights[term] = (1.0 + math.log(raw)) * self.idf(term)
        query_norm = math.sqrt(sum(w * w for w in query_weights.values())) or 1.0

        scores: dict[str, float] = {}
        for doc_id in candidates:
            total = 0.0
            for field_name in FIELD_NAMES:
                weight = self.field_weights.get(field_name, 0.0)
                if weight == 0.0:
                    continue
                dot = 0.0
                for term, q_weight in query_weights.items():
                    entry = self.index.postings_for(term, field_name)
                    if entry is None:
                        continue
                    posting = entry.postings.get(doc_id)
                    if posting is None:
                        continue
                    d_weight = (1.0 + math.log(posting.term_frequency)) * self.idf(term)
                    dot += q_weight * d_weight
                if dot == 0.0:
                    continue
                norm = self._document_norm(doc_id, field_name)
                if norm > 0.0:
                    total += weight * (dot / (norm * query_norm))
            if total > 0.0:
                scores[doc_id] = total
        return scores
