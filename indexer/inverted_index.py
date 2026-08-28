"""A positional inverted index, built from first principles.

REPRESENTATION AND ITS TRADE-OFF
--------------------------------
The index is a dictionary from term to a ``PostingsList``: the document
frequency plus, for each document containing the term, its term frequency and
the ordered positions at which it occurs.

    term -> df, {doc_id: (tf, [p1, p2, ...])}

The alternative representations were a document-term matrix and a database
table. A dense matrix is the wrong shape for text: with a vocabulary in the
thousands and documents of a few hundred terms, well over 99% of the cells are
zero, so the matrix spends its space recording absence. A database table with an
index on the term column gets the sparsity right but pays a query-planner round
trip per term, which is a poor trade when the whole index fits comfortably in
memory.

Positions are the expensive part. They turn each posting from two integers into
two integers plus a list whose length is the term frequency, so the postings
grow with total corpus length rather than with vocabulary. What they buy is
phrase query support: without them a quoted phrase degenerates into a
conjunction and matches any document containing the terms anywhere. That is the
whole reason to store them, and ``search/phrase.py`` is where the cost is repaid.

Positions are recorded over *surviving* tokens -- after stopword removal -- so
adjacency means adjacency in the analysed stream, not in the raw text.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator, Mapping

from .preprocess import Analyzer

__all__ = ["Posting", "PostingsList", "InvertedIndex", "FIELD_NAMES"]

# Fields are indexed separately so a term matching a title can be scored
# differently from the same term matching an author list.
FIELD_NAMES = ("title", "abstract", "authors", "keywords")


@dataclass
class Posting:
    """One document's entry in one term's postings list."""

    doc_id: str
    term_frequency: int
    positions: list[int] = field(default_factory=list)

    def to_json(self) -> list:
        # Serialised as a compact array rather than an object: at a few hundred
        # thousand postings the repeated JSON keys would dominate the file.
        return [self.doc_id, self.term_frequency, self.positions]

    @classmethod
    def from_json(cls, row: list) -> "Posting":
        return cls(doc_id=row[0], term_frequency=row[1], positions=list(row[2]))


@dataclass
class PostingsList:
    """All postings for one term, in one field."""

    document_frequency: int = 0
    postings: dict[str, Posting] = field(default_factory=dict)

    def add(self, doc_id: str, position: int) -> None:
        posting = self.postings.get(doc_id)
        if posting is None:
            posting = Posting(doc_id=doc_id, term_frequency=0, positions=[])
            self.postings[doc_id] = posting
            self.document_frequency += 1
        posting.term_frequency += 1
        posting.positions.append(position)

    def remove_document(self, doc_id: str) -> None:
        if self.postings.pop(doc_id, None) is not None:
            self.document_frequency -= 1

    def __iter__(self) -> Iterator[Posting]:
        return iter(self.postings.values())

    def __len__(self) -> int:
        return len(self.postings)


class InvertedIndex:
    """Term -> postings, per field, with the statistics the rankers need."""

    VERSION = 1

    def __init__(self, analyzer: Analyzer) -> None:
        self.analyzer = analyzer
        # field -> term -> PostingsList
        self.fields: dict[str, dict[str, PostingsList]] = {
            name: defaultdict(PostingsList) for name in FIELD_NAMES
        }
        # doc_id -> field -> token count, for length normalisation
        self.field_lengths: dict[str, dict[str, int]] = {}
        self.documents: dict[str, dict] = {}
        self.tombstones: dict[str, str] = {}

    # -- construction ------------------------------------------------------

    def add_document(self, doc_id: str, fields: Mapping[str, str], metadata: dict) -> None:
        """Index one document, replacing any existing copy of it.

        Replacement is delete-then-insert rather than a merge: a re-crawled
        publication whose title lost a word must not keep the removed term in its
        postings, and reconciling that in place is more error-prone than
        rebuilding one document's entries.
        """
        if doc_id in self.documents:
            self.remove_document(doc_id)
        self.tombstones.pop(doc_id, None)

        lengths: dict[str, int] = {}
        for field_name in FIELD_NAMES:
            text = fields.get(field_name, "") or ""
            tokens = self.analyzer.tokenise(text)
            postings = self.fields[field_name]
            for token in tokens:
                postings[token.term].add(doc_id, token.position)
            lengths[field_name] = len(tokens)

        self.field_lengths[doc_id] = lengths
        self.documents[doc_id] = dict(metadata)

    def remove_document(self, doc_id: str, tombstone: bool = False) -> bool:
        """Drop a document from the index, optionally recording why it went.

        Tombstoning matters for the weekly recrawl: without it, a publication
        withdrawn from the portal is indistinguishable from one that has not been
        seen yet, and the next run would re-add it.
        """
        if doc_id not in self.documents:
            return False
        for field_name in FIELD_NAMES:
            postings = self.fields[field_name]
            empty = []
            for term, entry in postings.items():
                if doc_id in entry.postings:
                    entry.remove_document(doc_id)
                    if len(entry) == 0:
                        empty.append(term)
            for term in empty:
                del postings[term]
        self.documents.pop(doc_id, None)
        self.field_lengths.pop(doc_id, None)
        if tombstone:
            from datetime import datetime, timezone
            self.tombstones[doc_id] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return True

    # -- statistics used by the rankers ------------------------------------

    @property
    def document_count(self) -> int:
        return len(self.documents)

    def postings_for(self, term: str, field_name: str) -> PostingsList | None:
        return self.fields[field_name].get(term)

    def document_frequency(self, term: str, field_name: str) -> int:
        entry = self.fields[field_name].get(term)
        return entry.document_frequency if entry else 0

    def documents_containing(self, term: str) -> set[str]:
        """Any-field document set for a term, used to bound candidate scoring."""
        found: set[str] = set()
        for field_name in FIELD_NAMES:
            entry = self.fields[field_name].get(term)
            if entry:
                found.update(entry.postings)
        return found

    def field_length(self, doc_id: str, field_name: str) -> int:
        return self.field_lengths.get(doc_id, {}).get(field_name, 0)

    def average_field_length(self, field_name: str) -> float:
        if not self.field_lengths:
            return 0.0
        total = sum(lengths.get(field_name, 0) for lengths in self.field_lengths.values())
        return total / len(self.field_lengths)

    def vocabulary(self, field_name: str | None = None) -> set[str]:
        if field_name:
            return set(self.fields[field_name])
        return {term for name in FIELD_NAMES for term in self.fields[name]}

    def statistics(self) -> dict:
        """The numbers the report quotes about index construction."""
        postings_count = sum(
            len(entry) for name in FIELD_NAMES for entry in self.fields[name].values()
        )
        position_count = sum(
            len(posting.positions)
            for name in FIELD_NAMES
            for entry in self.fields[name].values()
            for posting in entry
        )
        return {
            "documents": self.document_count,
            "tombstones": len(self.tombstones),
            "vocabulary": len(self.vocabulary()),
            "vocabulary_by_field": {name: len(self.fields[name]) for name in FIELD_NAMES},
            "postings": postings_count,
            "positions": position_count,
            "mean_field_length": {
                name: round(self.average_field_length(name), 2) for name in FIELD_NAMES
            },
        }

    # -- persistence -------------------------------------------------------

    def save(self, path: str | Path) -> Path:
        """Write the index as JSON.

        JSON rather than pickle, deliberately. A pickled index is opaque, is
        tied to the exact class definition that wrote it, and executes arbitrary
        code on load; the point of building this structure by hand is that a
        marker can open the file and see the postings. The cost is size and load
        time, both irrelevant at this corpus scale.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.VERSION,
            "analyzer": self.analyzer.describe(),
            "documents": self.documents,
            "field_lengths": self.field_lengths,
            "tombstones": self.tombstones,
            "fields": {
                name: {
                    term: [entry.document_frequency, [p.to_json() for p in entry]]
                    for term, entry in sorted(self.fields[name].items())
                }
                for name in FIELD_NAMES
            },
        }
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: str | Path, analyzer: Analyzer) -> "InvertedIndex":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload.get("version") != cls.VERSION:
            raise ValueError(
                f"index format version {payload.get('version')} != {cls.VERSION}; rebuild it"
            )
        stored = payload.get("analyzer", {})
        if stored != analyzer.describe():
            # A silently mismatched analyzer would mean query terms that cannot
            # match document terms -- the exact failure the shared pipeline
            # exists to prevent, so it is refused rather than warned about.
            raise ValueError(
                "index was built with a different analysis pipeline "
                f"({stored}) than the one supplied ({analyzer.describe()}); rebuild it"
            )
        index = cls(analyzer)
        index.documents = payload["documents"]
        index.field_lengths = payload["field_lengths"]
        index.tombstones = payload.get("tombstones", {})
        for name, terms in payload["fields"].items():
            target = index.fields[name]
            for term, (df, rows) in terms.items():
                entry = PostingsList(document_frequency=df)
                entry.postings = {row[0]: Posting.from_json(row) for row in rows}
                target[term] = entry
        return index
