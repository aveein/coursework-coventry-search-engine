"""Print the fitted clustering's centroid terms and external metrics."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> int:
    payload = json.loads(Path("data/results/evaluation.json").read_text(encoding="utf-8"))
    print(f"k={payload['k']}  documents={payload['documents']}  "
          f"features={payload['features']}  random_state={payload['random_state']}")
    print(f"labels: {payload['label_counts']}\n")

    print("=== top terms per centroid (unsupervised; labels never seen) ===")
    for cluster, terms in sorted(payload["cluster_terms"].items(), key=lambda kv: int(kv[0])):
        size = payload["cluster_sizes"].get(cluster, "?")
        print(f"  cluster {cluster} (n={size}): {', '.join(terms)}")

    print("\n=== external evaluation ===")
    for name, value in payload["metrics"].items():
        print(f"  {name:<32} {value:.4f}")

    print("\n=== contingency: true category x assigned cluster ===")
    clusters = sorted(next(iter(payload["contingency"].values())).keys(), key=int)
    print("  " + " " * 16 + "".join(f"c{c:<9}" for c in clusters) + "total")
    for label, row in payload["contingency"].items():
        cells = "".join(f"{row[c]:<10}" for c in clusters)
        print(f"  {label:<16}{cells}{sum(row.values())}")
    print("\nCluster identifiers are arbitrary: k-means is unsupervised, so a cluster")
    print("number carries no meaning beyond the terms listed above.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
