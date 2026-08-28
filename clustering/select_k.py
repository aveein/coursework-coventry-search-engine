"""Choose k empirically: inertia (elbow) and silhouette across a range.

Neither criterion is authoritative and they answer different questions, which is
why both are reported.

Inertia -- the within-cluster sum of squares -- decreases monotonically with k by
construction, since more centroids can always fit the data more tightly. It
therefore cannot identify a best k on its own; the "elbow" is a judgement about
where the marginal return falls away, and on text data that bend is often gentle
enough to be ambiguous.

Silhouette compares each point's mean distance to its own cluster against its
mean distance to the nearest other cluster, so it does have an interior optimum.
It is computed here with a cosine metric because that is the geometry the
representation was built for; using Euclidean distance on unnormalised vectors
would score length similarity rather than topical similarity.

    python -m clustering.select_k
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless: figures are written, never displayed
import matplotlib.pyplot as plt
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

from indexer.preprocess import analyzer_from_config

from .collect import load_config
from .corpus import Corpus
from .vectorise import VectoriserSpec, apply_lsa, densify, vectorise

__all__ = ["sweep_k", "plot_sweep"]


def sweep_k(
    matrix,
    k_values: list[int],
    random_state: int,
    n_init: int,
    max_iter: int,
    metric: str,
) -> list[dict[str, float]]:
    """Fit k-means at each k and record both criteria."""
    dense = densify(matrix)
    rows: list[dict[str, float]] = []
    for k in k_values:
        kmeans = KMeans(n_clusters=k, random_state=random_state, n_init=n_init, max_iter=max_iter)
        assignments = kmeans.fit_predict(matrix)
        # Silhouette is undefined for k=1 and for a degenerate partition where a
        # cluster ends up empty.
        silhouette = (
            float(silhouette_score(dense, assignments, metric=metric))
            if 1 < k < len(dense) and len(set(assignments)) > 1
            else float("nan")
        )
        rows.append({"k": k, "inertia": float(kmeans.inertia_), "silhouette": silhouette})
    return rows


def plot_sweep(rows: list[dict[str, float]], path: Path, chosen_k: int | None) -> None:
    ks = [row["k"] for row in rows]
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.2))

    left.plot(ks, [row["inertia"] for row in rows], marker="o")
    left.set_xlabel("k")
    left.set_ylabel("within-cluster sum of squares")
    left.set_title("Elbow (inertia)")
    left.grid(alpha=0.3)

    right.plot(ks, [row["silhouette"] for row in rows], marker="o", color="tab:orange")
    right.set_xlabel("k")
    right.set_ylabel("mean silhouette (cosine)")
    right.set_title("Silhouette")
    right.grid(alpha=0.3)

    if chosen_k is not None:
        for axis in (left, right):
            axis.axvline(chosen_k, linestyle="--", alpha=0.6, color="grey")
        right.annotate(f"selected k={chosen_k}", xy=(chosen_k, right.get_ylim()[1]),
                       xytext=(4, -12), textcoords="offset points", fontsize=9, color="grey")

    fig.suptitle("Choosing k: inertia and silhouette", fontsize=12)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sweep k and write the selection figure.")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--lsa", action="store_true", help="sweep in the LSA subspace instead")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    settings = config["clustering"]
    random_state = config["project"]["random_state"]

    corpus = Corpus.load(config["paths"]["corpus"])
    if len(corpus) == 0:
        raise SystemExit("corpus is empty -- run `python -m clustering.collect` first")

    analyzer = analyzer_from_config(config)
    spec = VectoriserSpec(
        name="tfidf-lsa" if args.lsa else "tfidf",
        min_df=settings["vectoriser"]["min_df"],
        max_df=settings["vectoriser"]["max_df"],
        sublinear_tf=settings["vectoriser"]["sublinear_tf"],
        use_idf=settings["vectoriser"]["use_idf"],
        lsa_components=settings["n_components_lsa"] if args.lsa else None,
    )
    matrix, _ = vectorise(spec, analyzer, corpus.texts)
    if args.lsa:
        matrix, _ = apply_lsa(matrix, settings["n_components_lsa"], random_state)

    k_values = list(range(settings["select_k"]["k_min"], settings["select_k"]["k_max"] + 1))
    rows = sweep_k(
        matrix,
        k_values=k_values,
        random_state=random_state,
        n_init=settings["kmeans"]["n_init"],
        max_iter=settings["kmeans"]["max_iter"],
        metric=settings["select_k"]["silhouette_metric"],
    )

    finite = [row for row in rows if not np.isnan(row["silhouette"])]
    chosen = max(finite, key=lambda row: row["silhouette"])["k"] if finite else None

    figures = Path(config["paths"]["figures"])
    results = Path(config["paths"]["results"])
    results.mkdir(parents=True, exist_ok=True)
    suffix = "_lsa" if args.lsa else ""
    plot_sweep(rows, figures / f"k_selection{suffix}.png", chosen)

    payload = {
        "representation": spec.describe(),
        "random_state": random_state,
        "documents": len(corpus),
        "features": int(matrix.shape[1]),
        "rows": rows,
        "k_by_silhouette": chosen,
        "true_label_count": len(corpus.label_counts()),
    }
    (results / f"k_selection{suffix}.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )

    print(f"{'k':>3}  {'inertia':>12}  {'silhouette':>11}")
    for row in rows:
        print(f"{row['k']:>3}  {row['inertia']:>12.4f}  {row['silhouette']:>11.4f}")
    print(f"\nsilhouette-optimal k = {chosen}   (ground-truth categories = {len(corpus.label_counts())})")
    print(f"figure: {figures / f'k_selection{suffix}.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
