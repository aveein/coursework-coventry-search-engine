"""Known-item retrieval: an effectiveness comparison that needs no human judge.

WHAT THIS MEASURES, AND WHAT IT DOES NOT
----------------------------------------
In a known-item task the relevant document is known by construction: a query is
built *from* a document, and the system is asked to return that document. No
relevance judgement is required, because the answer is fixed in advance.

This is a genuinely different question from topical relevance. It asks "can the
system find a specific paper I already know exists", not "which papers are about
this subject". It therefore complements the graded-judgement evaluation rather
than replacing it: it cannot tell us which ranker better satisfies a user
browsing a topic, and it should not be reported as if it could.

Two arms, because they are different difficulties:

* `title` -- the document's own title as the query. Easy, since titles are
  indexed with the heaviest field weight, so this mostly checks that retrieval is
  wired up correctly at all.
* `abstract` -- terms sampled from the document's abstract, never its title.
  Harder and far more discriminating, because it removes the title shortcut and
  forces the ranker to work from body evidence.

Sampling is seeded, so the query set is identical across rankers and reruns.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from pathlib import Path

import yaml

from .processor import QueryProcessor, load_processor

ARMS = ("title", "abstract")


def build_queries(processor: QueryProcessor, arm: str, terms: int, seed: int) -> list[tuple[str, str]]:
    """Return (query, expected_doc_id) pairs."""
    rng = random.Random(f"{seed}:{arm}")
    pairs: list[tuple[str, str]] = []
    for doc_id, record in sorted(processor.index.documents.items()):
        if arm == "title":
            query = record.get("title", "")
            if query:
                pairs.append((query, doc_id))
            continue

        abstract = record.get("abstract", "")
        if not abstract:
            continue
        # Sample from the abstract only, and drop any term that also appears in
        # the title, so the easy title match cannot leak into the hard arm.
        title_terms = set(processor.analyzer(record.get("title", "")))
        body = [t for t in dict.fromkeys(processor.analyzer(abstract)) if t not in title_terms]
        if len(body) < terms:
            continue
        pairs.append((" ".join(rng.sample(body, terms)), doc_id))
    return pairs


def rank_of(processor: QueryProcessor, query: str, expected: str, ranker: str, depth: int) -> int | None:
    results = processor.search(query, ranker=ranker, limit=depth)
    for position, result in enumerate(results.results, start=1):
        if result.doc_id == expected:
            return position
    return None


def run_arm(processor: QueryProcessor, arm: str, terms: int, seed: int, depth: int) -> dict:
    pairs = build_queries(processor, arm, terms, seed)
    out: dict[str, dict] = {}
    for ranker in ("tfidf", "bm25"):
        ranks = [rank_of(processor, q, d, ranker, depth) for q, d in pairs]
        found = [r for r in ranks if r is not None]
        reciprocal = [1.0 / r for r in found] + [0.0] * (len(ranks) - len(found))
        out[ranker] = {
            "queries": len(pairs),
            "success_at_1": sum(1 for r in found if r == 1) / len(pairs),
            "success_at_10": sum(1 for r in found if r <= 10) / len(pairs),
            "mrr": statistics.mean(reciprocal),
            "median_rank_when_found": statistics.median(found) if found else None,
            "not_found": len(ranks) - len(found),
        }
    return {"arm": arm, "terms": terms, "rankers": out}


def to_markdown(payload: dict) -> str:
    lines = ["| Arm | Ranker | Queries | Success@1 | Success@10 | MRR |",
             "|---|---|---|---|---|---|"]
    for arm in payload["arms"]:
        label = ("Title as query" if arm["arm"] == "title"
                 else f"{arm['terms']} abstract terms")
        for ranker, s in arm["rankers"].items():
            name = "TF-IDF (cosine)" if ranker == "tfidf" else "BM25F"
            lines.append(f"| {label} | {name} | {s['queries']} | {s['success_at_1']:.3f} "
                         f"| {s['success_at_10']:.3f} | {s['mrr']:.3f} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Known-item retrieval evaluation.")
    parser.add_argument("--terms", type=int, default=4, help="terms sampled for the abstract arm")
    parser.add_argument("--depth", type=int, default=50)
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    seed = config["project"]["random_state"]
    processor = load_processor(config)

    payload = {
        "documents": processor.index.document_count,
        "random_state": seed,
        "depth": args.depth,
        "arms": [run_arm(processor, arm, args.terms, seed, args.depth) for arm in ARMS],
    }

    results = Path(config["paths"]["results"])
    results.mkdir(parents=True, exist_ok=True)
    (results / "known_item.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (results / "known_item.md").write_text(to_markdown(payload) + "\n", encoding="utf-8")

    print(f"corpus {payload['documents']} documents | seed {seed} | depth {args.depth}\n")
    print(to_markdown(payload))
    print("\nKnown-item retrieval fixes the relevant document by construction, so no")
    print("human judgement is involved. It measures whether a specific known paper")
    print("can be found, not which ranker better serves a topical browse.")
    print("\nwritten: data/results/known_item.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
