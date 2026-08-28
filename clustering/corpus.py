"""The labelled document collection and its provenance record.

Two files are written rather than one. ``documents.jsonl`` is the corpus the
model consumes; ``provenance.jsonl`` is the citation record -- source URL, title,
licence, retrieval timestamp and the category page a document was found under.
Keeping them separate means the corpus can be regenerated, filtered or shuffled
without disturbing the evidence that says where each item came from, and the
report can cite the collection properly without reverse-engineering it from the
model's input.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator, Sequence

__all__ = ["Document", "Provenance", "Corpus"]


@dataclass(frozen=True)
class Document:
    """One labelled document.

    ``label`` is the ground truth used *only* for external evaluation after
    clustering. It is never shown to the vectoriser or to k-means: the method
    must remain unsupervised for the evaluation to mean anything.
    """

    doc_id: str
    text: str
    label: str
    title: str = ""


@dataclass(frozen=True)
class Provenance:
    """Everything needed to cite a document and to reproduce its retrieval."""

    doc_id: str
    url: str
    title: str
    category: str
    label: str
    source: str
    licence: str
    licence_url: str
    accessed_utc: str
    published: str = ""
    character_count: int = 0

    @staticmethod
    def now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Corpus:
    """A collection plus its provenance, loadable and savable as JSON Lines."""

    documents: list[Document] = field(default_factory=list)
    provenance: list[Provenance] = field(default_factory=list)

    # -- construction ------------------------------------------------------

    def add(self, document: Document, provenance: Provenance) -> None:
        self.documents.append(document)
        self.provenance.append(provenance)

    def __len__(self) -> int:
        return len(self.documents)

    def __iter__(self) -> Iterator[Document]:
        return iter(self.documents)

    # -- views used by the model and the report ---------------------------

    @property
    def texts(self) -> list[str]:
        return [document.text for document in self.documents]

    @property
    def labels(self) -> list[str]:
        return [document.label for document in self.documents]

    def label_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for label in self.labels:
            counts[label] = counts.get(label, 0) + 1
        return dict(sorted(counts.items()))

    def describe(self) -> dict[str, object]:
        """Corpus statistics the report must quote alongside any result."""
        lengths = [len(document.text.split()) for document in self.documents]
        return {
            "documents": len(self.documents),
            "labels": self.label_counts(),
            "mean_words": round(sum(lengths) / len(lengths), 1) if lengths else 0.0,
            "min_words": min(lengths) if lengths else 0,
            "max_words": max(lengths) if lengths else 0,
            "sources": sorted({p.source for p in self.provenance}),
            "licences": sorted({p.licence for p in self.provenance}),
        }

    # -- persistence -------------------------------------------------------

    def save(self, directory: str | Path) -> None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        _write_jsonl(directory / "documents.jsonl", (asdict(d) for d in self.documents))
        _write_jsonl(directory / "provenance.jsonl", (asdict(p) for p in self.provenance))

    @classmethod
    def load(cls, directory: str | Path) -> "Corpus":
        directory = Path(directory)
        documents = [Document(**row) for row in _read_jsonl(directory / "documents.jsonl")]
        provenance_path = directory / "provenance.jsonl"
        provenance = (
            [Provenance(**row) for row in _read_jsonl(provenance_path)]
            if provenance_path.exists()
            else []
        )
        return cls(documents=documents, provenance=provenance)

    def citation_lines(self) -> list[str]:
        """Attribution lines satisfying the sources' licence terms.

        CC BY requires attribution of title, source and licence; producing these
        mechanically from the provenance record is safer than assembling them by
        hand for a few hundred documents.
        """
        return [
            f"'{p.title}', {p.source}, {p.url} (accessed {p.accessed_utc[:10]}), licensed {p.licence}"
            for p in self.provenance
        ]


def _write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def stratified_summary(labels: Sequence[str]) -> str:
    counts: dict[str, int] = {}
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
    return ", ".join(f"{label}={count}" for label, count in sorted(counts.items()))
