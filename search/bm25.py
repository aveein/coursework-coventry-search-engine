"""BM25F: the probabilistic ranker, extended properly across fields.

WHY BM25 DIFFERS FROM TF-IDF
----------------------------
Two mechanisms, both absent from the cosine baseline.

*Saturation.* The term-frequency contribution is tf/(k1 + tf), which approaches
an asymptote: the tenth occurrence of a term adds far less than the second. Log
term frequency damps, but does not bound; BM25 does.

*Length normalisation with a tunable strength.* The `b` parameter interpolates
between no normalisation (b=0) and full normalisation by relative field length
(b=1), rather than the all-or-nothing choice cosine forces.

WHY BM25F RATHER THAN A WEIGHTED SUM OF BM25 SCORES
---------------------------------------------------
This is the part that is easy to get wrong, and the report should say so. It is
tempting to score each field with BM25 and add the results with weights, or to
multiply term frequencies by a field weight before scoring. Both break the
saturation semantics: saturation is a function of *total* evidence for a term in
a document, so it must be applied once, after the per-field contributions have
been combined. BM25F therefore accumulates a weighted, length-normalised
pseudo-frequency across fields first, and saturates that sum:

    tf~(t) = sum_f  w_f * tf(t,f) / (1 - b_f + b_f * len_f / avglen_f)
    score  = sum_t  idf(t) * tf~(t) / (k1 + tf~(t))

Applying saturation per field and summing would let a term saturate four times
over and would reward documents for spreading a term thinly across fields.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from indexer.inverted_index import FIELD_NAMES, InvertedIndex

from .query import ParsedQuery

__all__ = ["BM25FRanker"]


@dataclass
class BM25FRanker:
    index: InvertedIndex
    field_weights: dict[str, float]
    field_b: dict[str, float]
    k1: float = 1.2
    name: str = "bm25f"

    def idf(self, term: str) -> float:
        """Robertson-Sparck Jones IDF with the standard 0.5 corrections.

        The +1 outside the logarithm keeps the weight positive for terms
        appearing in more than half the collection; without it those terms would
        contribute negatively and could push a matching document below a
        non-matching one, which is indefensible to a user.
        """
        n = self.index.document_count
        df = len(self.index.documents_containing(term))
        return math.log(1.0 + (n - df + 0.5) / (df + 0.5))

    def _pseudo_frequency(self, term: str, doc_id: str) -> float:
        total = 0.0
        for field_name in FIELD_NAMES:
            weight = self.field_weights.get(field_name, 0.0)
            if weight == 0.0:
                continue
            entry = self.index.postings_for(term, field_name)
            if entry is None:
                continue
            posting = entry.postings.get(doc_id)
            if posting is None:
                continue
            average = self.index.average_field_length(field_name) or 1.0
            length = self.index.field_length(doc_id, field_name)
            b = self.field_b.get(field_name, 0.75)
            normaliser = 1.0 - b + b * (length / average)
            total += weight * posting.term_frequency / (normaliser or 1.0)
        return total

    def score(self, query: ParsedQuery, candidates: set[str]) -> dict[str, float]:
        terms = query.all_terms
        if not terms or not candidates:
            return {}

        unique_terms = list(dict.fromkeys(terms))
        idfs = {term: self.idf(term) for term in unique_terms}

        scores: dict[str, float] = {}
        for doc_id in candidates:
            total = 0.0
            for term in unique_terms:
                pseudo = self._pseudo_frequency(term, doc_id)
                if pseudo <= 0.0:
                    continue
                total += idfs[term] * pseudo / (self.k1 + pseudo)
            if total > 0.0:
                scores[doc_id] = total
        return scores
