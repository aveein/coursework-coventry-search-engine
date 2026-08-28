"""Measure query latency over the real index and the real query set.

Reports median and maximum rather than a mean. Latency distributions are
right-skewed -- one cold cache or one very common term drags a mean upward -- so
a mean would describe a run that never happened. The first pass over each query
is discarded and reported separately, because it measures interpreter and cache
warm-up rather than retrieval.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

import yaml

from search.processor import load_processor


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    processor = load_processor(config)
    queries = [q.strip() for q in Path("data/eval/queries.txt").read_text(encoding="utf-8").splitlines()
               if q.strip() and not q.startswith("#")]

    out: dict[str, dict] = {}
    print(f"corpus: {processor.index.document_count} documents, "
          f"{len(processor.index.vocabulary())} terms | {len(queries)} queries "
          f"x {args.repeats} repeats\n")

    for ranker in ("tfidf", "bm25"):
        cold: list[float] = []
        warm: list[float] = []
        for query in queries:
            started = time.perf_counter()
            processor.search(query, ranker=ranker)
            cold.append((time.perf_counter() - started) * 1000)
            for _ in range(args.repeats):
                started = time.perf_counter()
                processor.search(query, ranker=ranker)
                warm.append((time.perf_counter() - started) * 1000)

        out[ranker] = {
            "median_ms": round(statistics.median(warm), 2),
            "max_ms": round(max(warm), 2),
            "min_ms": round(min(warm), 2),
            "p95_ms": round(sorted(warm)[int(0.95 * len(warm))], 2),
            "first_call_median_ms": round(statistics.median(cold), 2),
            "first_call_max_ms": round(max(cold), 2),
            "samples": len(warm),
        }
        s = out[ranker]
        print(f"{ranker:<6} median {s['median_ms']:>7.2f} ms   p95 {s['p95_ms']:>7.2f} ms   "
              f"max {s['max_ms']:>7.2f} ms   (n={s['samples']})")
        print(f"{'':<6} first call on each query: median {s['first_call_median_ms']:.2f} ms, "
              f"max {s['first_call_max_ms']:.2f} ms")

    payload = {"documents": processor.index.document_count, "queries": len(queries),
               "repeats": args.repeats, "rankers": out}
    Path("data/results").mkdir(parents=True, exist_ok=True)
    Path("data/results/latency.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("\nwritten: data/results/latency.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
