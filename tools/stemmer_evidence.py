"""Show what Porter stemming actually buys on this corpus and these queries.

The vocabulary-compression figure says what stemming does to the index. It says
nothing about whether that helped anyone find anything. This builds a second
index with normalisation switched off, runs the real query set against both, and
names documents that are retrievable only because of stemming.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from indexer.build_index import fields_for, fingerprint
from indexer.inverted_index import InvertedIndex
from indexer.preprocess import analyzer_from_config
from search.processor import QueryProcessor


def build(config: dict, records: list[dict], normaliser: str) -> QueryProcessor:
    analyzer = analyzer_from_config(config, normaliser_override=normaliser)
    index = InvertedIndex(analyzer)
    for record in records:
        metadata = dict(record)
        metadata["fingerprint"] = fingerprint(record)
        index.add_document(record["doc_id"], fields_for(record), metadata)
    return QueryProcessor(index, config)


def main() -> int:
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    records = json.loads(Path("data/corpus/publications.json").read_text(encoding="utf-8"))
    queries = [q.strip() for q in Path("data/eval/queries.txt").read_text(encoding="utf-8").splitlines()
               if q.strip() and not q.startswith("#")]

    porter = build(config, records, "porter")
    plain = build(config, records, "none")
    print(f"corpus {len(records)} documents | "
          f"porter vocab {len(porter.index.vocabulary())}, "
          f"unstemmed vocab {len(plain.index.vocabulary())}\n")

    print(f"{'query':<34}{'porter':>8}{'none':>7}{'gain':>7}")
    rows = []
    for query in queries:
        a = porter.search(query, limit=1000)
        b = plain.search(query, limit=1000)
        rows.append((query, a.total, b.total, a.total - b.total))
        print(f"{query:<34}{a.total:>8}{b.total:>7}{a.total - b.total:>+7}")

    best = max(rows, key=lambda r: r[3])
    query = best[0]
    print(f"\nlargest gain: {query!r}  ({best[2]} -> {best[1]}, {best[3]:+d} documents)")

    a_ids = {r.doc_id for r in porter.search(query, limit=1000).results}
    b_ids = {r.doc_id for r in plain.search(query, limit=1000).results}
    only = a_ids - b_ids
    print(f"retrievable ONLY with stemming: {len(only)} documents. Examples:\n")
    for doc_id in list(only)[:4]:
        title = porter.index.documents[doc_id]["title"]
        print(f"  {title[:74]}")

    analyzer = porter.analyzer
    print(f"\nwhy: query {query!r} analyses to {analyzer(query)}")
    for surface in ("nursing", "nurse", "nurses", "education", "educational", "educating"):
        print(f"  {surface:<12} porter -> {analyzer(surface)}   "
              f"unstemmed -> {plain.analyzer(surface)}")

    Path("data/results").mkdir(parents=True, exist_ok=True)
    Path("data/results/stemmer_evidence.json").write_text(json.dumps({
        "porter_vocab": len(porter.index.vocabulary()),
        "unstemmed_vocab": len(plain.index.vocabulary()),
        "per_query": [{"query": q, "porter": p, "none": n, "gain": g} for q, p, n, g in rows],
        "best_query": query,
        "only_with_stemming": sorted(only),
    }, indent=2), encoding="utf-8")
    print("\nwritten: data/results/stemmer_evidence.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
