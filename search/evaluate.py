"""Compare TF-IDF and BM25F over one query set, using graded relevance judgements.

    python3 -m search.evaluate --pool      # build the judging pool (do this first)
    python3 -m search.evaluate             # score both rankers once judged

WHY POOLING RATHER THAN JUDGING EVERYTHING
------------------------------------------
Judging all documents for all queries is infeasible even at this corpus size, and
judging only one ranker's output biases the comparison towards it. The standard
answer, from TREC, is to pool: run every system, take the union of the top-k from
each, judge that pool blind, and treat unjudged documents as non-relevant. That
last assumption is the known weakness of pooling and is stated rather than hidden
-- a document neither system retrieved is never judged, so recall-based measures
are optimistic for both.

The judgements themselves are NOT generated here. A relevance judgement is an
editorial act; producing one automatically would make the evaluation circular and
the reported numbers meaningless.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import yaml

from .processor import QueryProcessor, load_processor

__all__ = ["precision_at_k", "average_precision", "ndcg_at_k"]

RANKERS = ("tfidf", "bm25")


def precision_at_k(ranked: list[str], relevant: dict[str, int], k: int) -> float:
    """Fraction of the top k that is relevant (grade >= 1)."""
    if k == 0:
        return 0.0
    top = ranked[:k]
    hits = sum(1 for doc_id in top if relevant.get(doc_id, 0) >= 1)
    return hits / k


def average_precision(ranked: list[str], relevant: dict[str, int]) -> float:
    """Mean of the precisions at each relevant document's rank.

    Rewards placing relevant documents early, which precision at a fixed cut-off
    cannot see: two rankings with the same P@5 differ in average precision if one
    puts its relevant documents first.
    """
    total = sum(1 for grade in relevant.values() if grade >= 1)
    if total == 0:
        return 0.0
    hits = 0
    accumulated = 0.0
    for position, doc_id in enumerate(ranked, start=1):
        if relevant.get(doc_id, 0) >= 1:
            hits += 1
            accumulated += hits / position
    return accumulated / total


def ndcg_at_k(ranked: list[str], relevant: dict[str, int], k: int) -> float:
    """Normalised discounted cumulative gain.

    The only measure here that uses the *grades* rather than collapsing them to
    binary, which is the reason for judging on a 0/1/2 scale: it distinguishes a
    ranking that puts a marginally relevant document first from one that leads
    with a highly relevant one.
    """
    def dcg(order: list[int]) -> float:
        return sum(
            (2 ** grade - 1) / math.log2(position + 1)
            for position, grade in enumerate(order[:k], start=1)
        )

    gains = [relevant.get(doc_id, 0) for doc_id in ranked]
    ideal = sorted(relevant.values(), reverse=True)
    best = dcg(ideal)
    return (dcg(gains) / best) if best > 0 else 0.0


def build_pool(processor: QueryProcessor, queries: list[str], depth: int, out: Path) -> None:
    """Write a judging template: the union of both rankers' top-`depth`."""
    pool: dict[str, dict] = {}
    for query in queries:
        seen: dict[str, dict] = {}
        for ranker in RANKERS:
            for result in processor.search(query, ranker=ranker, limit=depth).results:
                seen.setdefault(result.doc_id, {
                    "title": result.title,
                    "year": result.year,
                    "url": result.url,
                    "grade": None,  # 0 not relevant, 1 relevant, 2 highly relevant
                })
        pool[query] = seen

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "_instructions": (
            "Set every 'grade' to 0 (not relevant), 1 (relevant) or 2 (highly relevant). "
            "Judge on the publication itself, not on where it was ranked. Leave nothing null."
        ),
        "pool_depth": depth,
        "queries": pool,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    judged = sum(len(v) for v in pool.values())
    print(f"pool written: {out}  ({len(queries)} queries, {judged} documents to judge)")


def evaluate(processor: QueryProcessor, judgements: dict, k: int = 10) -> dict:
    rows = []
    for ranker in RANKERS:
        per_query = []
        for query, judged in judgements["queries"].items():
            relevant = {
                doc_id: entry["grade"]
                for doc_id, entry in judged.items()
                if entry.get("grade") is not None
            }
            ranked = [r.doc_id for r in processor.search(query, ranker=ranker, limit=k).results]
            per_query.append({
                "query": query,
                "p_at_5": precision_at_k(ranked, relevant, 5),
                "average_precision": average_precision(ranked, relevant),
                "ndcg_at_10": ndcg_at_k(ranked, relevant, 10),
            })
        rows.append({
            "ranker": ranker,
            "queries": len(per_query),
            "p_at_5": sum(r["p_at_5"] for r in per_query) / max(len(per_query), 1),
            "map": sum(r["average_precision"] for r in per_query) / max(len(per_query), 1),
            "ndcg_at_10": sum(r["ndcg_at_10"] for r in per_query) / max(len(per_query), 1),
            "per_query": per_query,
        })
    return {"rows": rows}


def to_markdown(result: dict) -> str:
    lines = [
        "| Ranker | Queries | P@5 | MAP | nDCG@10 |",
        "|---|---|---|---|---|",
    ]
    for row in result["rows"]:
        label = "TF-IDF (cosine)" if row["ranker"] == "tfidf" else "BM25F"
        lines.append(
            f"| {label} | {row['queries']} | {row['p_at_5']:.3f} | "
            f"{row['map']:.3f} | {row['ndcg_at_10']:.3f} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TF-IDF vs BM25F over a judged query set.")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--pool", action="store_true", help="write the judging template")
    parser.add_argument("--depth", type=int, default=10, help="pool depth per ranker")
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    processor = load_processor(config)

    queries_path = Path("data/eval/queries.txt")
    judgements_path = Path("data/eval/judgements.json")

    if not queries_path.exists():
        raise SystemExit(f"no query set at {queries_path} -- one query per line")
    queries = [q.strip() for q in queries_path.read_text(encoding="utf-8").splitlines()
               if q.strip() and not q.startswith("#")]

    if args.pool:
        build_pool(processor, queries, args.depth, judgements_path)
        return 0

    if not judgements_path.exists():
        raise SystemExit(f"no judgements at {judgements_path} -- run with --pool first")
    judgements = json.loads(judgements_path.read_text(encoding="utf-8"))
    ungraded = [
        f"{q} / {d}" for q, docs in judgements["queries"].items()
        for d, e in docs.items() if e.get("grade") is None
    ]
    if ungraded:
        print(f"WARNING: {len(ungraded)} pooled documents are still unjudged; "
              "they will be treated as non-relevant.")

    result = evaluate(processor, judgements)
    results_dir = Path(config["paths"]["results"])
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "retrieval_eval.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (results_dir / "retrieval_eval.md").write_text(to_markdown(result) + "\n", encoding="utf-8")

    print(to_markdown(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
