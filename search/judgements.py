"""Loading, ordering and saving relevance judgements.

WHY THE PRESENTATION ORDER IS SHUFFLED
--------------------------------------
The pool is built by taking the top-k from each ranker, so its natural insertion
order *is* roughly the ranking. Judging in that order would show the assessor
the systems' opinions before their own, which is precisely the bias pooling
exists to avoid. Items are therefore shuffled within each query under a fixed
seed: blind to rank, but reproducible, so two runs present the same sequence.

Grades are written back after every single judgement rather than at the end. A
hundred-plus judgements is more than one sitting, and losing a session's work to
a closed tab would guarantee the evaluation never gets done.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

__all__ = ["JudgementSet", "GRADES"]

# A three-point scale rather than binary: nDCG uses the grades directly, so it
# can distinguish a ranking that leads with a marginal hit from one that leads
# with a strong one. Anything finer than three points is hard to apply
# consistently by a single assessor.
GRADES = {
    0: ("Not relevant", "does not address the query"),
    1: ("Relevant", "addresses the query, or a substantial part of it"),
    2: ("Highly relevant", "squarely on topic; a user would want this first"),
}


@dataclass
class JudgementItem:
    index: int
    query: str
    doc_id: str
    title: str
    year: int | None
    url: str
    grade: int | None
    abstract: str = ""
    authors: str = ""


class JudgementSet:
    """The pooled judging task, as a flat, stably-ordered list."""

    def __init__(self, path: Path, seed: int = 42) -> None:
        self.path = Path(path)
        self.seed = seed
        self.data = json.loads(self.path.read_text(encoding="utf-8"))
        self._order = self._build_order()

    def _build_order(self) -> list[tuple[str, str]]:
        order: list[tuple[str, str]] = []
        for query, documents in self.data["queries"].items():
            ids = list(documents)
            random.Random(f"{self.seed}:{query}").shuffle(ids)
            order.extend((query, doc_id) for doc_id in ids)
        return order

    def __len__(self) -> int:
        return len(self._order)

    @property
    def graded(self) -> int:
        return sum(
            1 for _, docs in self.data["queries"].items()
            for entry in docs.values() if entry.get("grade") is not None
        )

    def item(self, index: int, enrich=None) -> JudgementItem | None:
        if not 0 <= index < len(self._order):
            return None
        query, doc_id = self._order[index]
        entry = self.data["queries"][query][doc_id]
        extra = enrich(doc_id) if enrich else {}
        return JudgementItem(
            index=index,
            query=query,
            doc_id=doc_id,
            title=entry.get("title", ""),
            year=entry.get("year"),
            url=entry.get("url", ""),
            grade=entry.get("grade"),
            abstract=extra.get("abstract", ""),
            authors=extra.get("authors", ""),
        )

    def next_ungraded(self, after: int = -1) -> int | None:
        """First unjudged item at or after `after` + 1, wrapping once."""
        span = list(range(after + 1, len(self._order))) + list(range(0, after + 1))
        for index in span:
            query, doc_id = self._order[index]
            if self.data["queries"][query][doc_id].get("grade") is None:
                return index
        return None

    def set_grade(self, index: int, grade: int) -> None:
        query, doc_id = self._order[index]
        self.data["queries"][query][doc_id]["grade"] = int(grade)
        self.save()

    def save(self) -> None:
        self.path.write_text(
            json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def per_query_progress(self) -> list[dict]:
        rows = []
        for query, documents in self.data["queries"].items():
            done = sum(1 for e in documents.values() if e.get("grade") is not None)
            rows.append({
                "query": query,
                "done": done,
                "total": len(documents),
                "relevant": sum(1 for e in documents.values() if (e.get("grade") or 0) >= 1),
            })
        return rows
