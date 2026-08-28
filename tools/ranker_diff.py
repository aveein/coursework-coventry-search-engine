"""Find and display queries where TF-IDF and BM25F disagree most.

Disagreement is scored as the number of documents in one ranker's top-k that the
other does not place in its top-k, plus the total rank displacement of those that
appear in both. That is deliberately crude, but it is enough to select a query
worth writing about, and the orderings are printed in full so the mechanism can
be argued from the evidence rather than from the score.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from search.processor import load_processor


def divergence(a: list[str], b: list[str]) -> tuple[int, int]:
    only = len(set(a) ^ set(b))
    shared = set(a) & set(b)
    displacement = sum(abs(a.index(d) - b.index(d)) for d in shared)
    return only, displacement


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--show", type=int, default=1)
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    processor = load_processor(config)
    queries = [q.strip() for q in Path("data/eval/queries.txt").read_text(encoding="utf-8").splitlines()
               if q.strip() and not q.startswith("#")]

    scored = []
    for query in queries:
        tf = processor.search(query, ranker="tfidf", limit=args.k)
        bm = processor.search(query, ranker="bm25", limit=args.k)
        a = [r.doc_id for r in tf.results]
        b = [r.doc_id for r in bm.results]
        only, disp = divergence(a, b)
        scored.append((only + disp, only, disp, query, tf, bm))

    scored.sort(reverse=True, key=lambda row: row[0])
    print(f"top-{args.k} disagreement across {len(queries)} queries "
          f"(unshared documents + rank displacement):\n")
    for total, only, disp, query, _, _ in scored:
        print(f"  {total:>3}   unshared {only:>2}   displacement {disp:>2}   {query}")

    for total, only, disp, query, tf, bm in scored[:args.show]:
        print(f"\n{'=' * 78}\nQUERY: {query}   "
              f"(tfidf {tf.total} results, bm25 {bm.total} results)\n{'=' * 78}")
        for label, response in (("TF-IDF (cosine)", tf), ("BM25F", bm)):
            print(f"\n{label}")
            for position, result in enumerate(response.results, start=1):
                print(f" {position}. [{result.score:>8.4f}] {result.title[:66]}")
                print(f"     {result.year}  authors={len(result.authors)}  "
                      f"abstract={'yes' if processor.index.documents[result.doc_id].get('abstract') else 'NO'}"
                      f"  len={processor.index.field_length(result.doc_id, 'abstract')}")

    Path("data/results").mkdir(parents=True, exist_ok=True)
    Path("data/results/ranker_divergence.json").write_text(json.dumps([
        {"query": q, "unshared": o, "displacement": d,
         "tfidf": [r.doc_id for r in tf.results], "bm25": [r.doc_id for r in bm.results]}
        for _, o, d, q, tf, bm in scored], indent=2), encoding="utf-8")
    print("\nwritten: data/results/ranker_divergence.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
