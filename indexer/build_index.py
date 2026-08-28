"""CLI: build or incrementally update the inverted index from the crawled corpus.

    python3 -m indexer.build_index                 # incremental update
    python3 -m indexer.build_index --rebuild       # discard and rebuild

INCREMENTAL BY DEFAULT. The weekly recrawl must not rebuild from scratch: a
rebuild loses the tombstones that distinguish a withdrawn publication from one
that has not been seen yet, and it discards the record of when each document
entered the index. Three cases are handled explicitly -- new documents are
added, changed documents are re-indexed, and documents that have left the portal
are tombstoned rather than deleted.

Change detection compares a content fingerprint rather than the crawl timestamp,
because a recrawl that returns byte-identical content should be a no-op.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import yaml

from .inverted_index import InvertedIndex
from .preprocess import analyzer_from_config


def load_config(path: str = "config.yaml") -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def fingerprint(record: dict) -> str:
    """Stable hash of the indexed fields only.

    Deliberately excludes crawl metadata: if only the fetch time changed, the
    document has not changed and must not be re-indexed.
    """
    payload = json.dumps(
        {
            "title": record.get("title", ""),
            "abstract": record.get("abstract", ""),
            "year": record.get("year"),
            "authors": [a.get("name", "") for a in record.get("authors", [])],
            "organisations": record.get("organisations", []),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def fields_for(record: dict) -> dict[str, str]:
    """Map a publication onto the index's fields.

    Author names are indexed as a field so that searching for a researcher finds
    their work; keywords carry the organisation names, which is how a query for
    the centre itself retrieves anything at all.
    """
    return {
        "title": record.get("title", ""),
        "abstract": record.get("abstract", ""),
        "authors": " ".join(a.get("name", "") for a in record.get("authors", [])),
        "keywords": " ".join(record.get("organisations", []) or [])
        + " "
        + (record.get("publication_type", "") or ""),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or update the inverted index.")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--rebuild", action="store_true", help="discard the existing index")
    parser.add_argument("--corpus", type=Path)
    args = parser.parse_args(argv)

    config = load_config(args.config)
    analyzer = analyzer_from_config(config)
    corpus_path = args.corpus or Path(config["paths"]["corpus"]) / "publications.json"
    index_path = Path(config["paths"]["models"]) / "index.json"

    if not corpus_path.exists():
        raise SystemExit(f"no corpus at {corpus_path} -- run `python3 -m crawler.crawl` first")

    records = json.loads(corpus_path.read_text(encoding="utf-8"))
    started = time.perf_counter()

    index = None
    if index_path.exists() and not args.rebuild:
        try:
            index = InvertedIndex.load(index_path, analyzer)
        except ValueError as error:
            print(f"existing index rejected ({error}); rebuilding")
    if index is None:
        index = InvertedIndex(analyzer)

    seen: set[str] = set()
    added = updated = unchanged = 0
    for record in records:
        doc_id = record["doc_id"]
        seen.add(doc_id)
        digest = fingerprint(record)
        existing = index.documents.get(doc_id)
        if existing is None:
            state = "added"
            added += 1
        elif existing.get("fingerprint") != digest:
            state = "updated"
            updated += 1
        else:
            unchanged += 1
            continue

        metadata = dict(record)
        metadata["fingerprint"] = digest
        metadata["indexed_state"] = state
        index.add_document(doc_id, fields_for(record), metadata)

    removed = 0
    for doc_id in list(index.documents):
        if doc_id not in seen:
            index.remove_document(doc_id, tombstone=True)
            removed += 1

    index.save(index_path)
    elapsed = time.perf_counter() - started

    stats = index.statistics()
    stats.update({
        "added": added,
        "updated": updated,
        "unchanged": unchanged,
        "tombstoned_this_run": removed,
        "build_seconds": round(elapsed, 3),
        "index_bytes": index_path.stat().st_size,
    })
    results = Path(config["paths"]["results"])
    results.mkdir(parents=True, exist_ok=True)
    (results / "index_stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")

    print(json.dumps(stats, indent=2))
    print(f"\nindex written: {index_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
