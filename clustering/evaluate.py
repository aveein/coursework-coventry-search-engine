"""Fit the final model and evaluate it internally and externally.

Internal evaluation (silhouette) asks whether the partition is geometrically
well-separated. External evaluation asks whether it agrees with the known
categories -- which is available here only because the corpus happens to carry
labels, and is not information the clustering was given.

WHY these four external measures rather than accuracy: cluster IDs are arbitrary,
so there is no correspondence between "cluster 2" and "politics" to be accurate
about. Every measure below is invariant to relabelling.

* Adjusted Rand Index counts agreeing pairs of documents, corrected for the
  agreement expected by chance. The correction matters: the unadjusted Rand index
  of a random partition rises towards 1 as k grows, so uncorrected values cannot
  be compared across k.
* Normalised Mutual Information measures shared information between partition and
  labels. Plain NMI is also biased upward by large k, so the chance-adjusted AMI
  is reported next to it.
* Homogeneity and completeness are the two halves that V-measure averages, and
  they are worth more separately than together: low homogeneity with high
  completeness means clusters are too coarse (categories merged), the reverse
  means they are too fine (a category split across clusters).

    python -m clustering.evaluate --k 3
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    adjusted_mutual_info_score,
    adjusted_rand_score,
    completeness_score,
    homogeneity_score,
    normalized_mutual_info_score,
    silhouette_score,
    v_measure_score,
)

from indexer.preprocess import analyzer_from_config

from .collect import load_config
from .corpus import Corpus
from .model import fit_model
from .vectorise import VectoriserSpec, apply_lsa, densify, vectorise

__all__ = ["external_metrics", "contingency", "plot_contingency"]


def external_metrics(true_labels: list[str], assignments: np.ndarray) -> dict[str, float]:
    return {
        "adjusted_rand_index": float(adjusted_rand_score(true_labels, assignments)),
        "normalised_mutual_information": float(
            normalized_mutual_info_score(true_labels, assignments)
        ),
        "adjusted_mutual_information": float(
            adjusted_mutual_info_score(true_labels, assignments)
        ),
        "homogeneity": float(homogeneity_score(true_labels, assignments)),
        "completeness": float(completeness_score(true_labels, assignments)),
        "v_measure": float(v_measure_score(true_labels, assignments)),
    }


def contingency(true_labels: list[str], assignments: np.ndarray) -> dict[str, dict[int, int]]:
    """Cross-tabulation of true category against assigned cluster.

    This is the table that turns a single ARI number into a diagnosis: it shows
    *which* categories were confused, which a scalar cannot.
    """
    table: dict[str, Counter] = {label: Counter() for label in sorted(set(true_labels))}
    for label, cluster in zip(true_labels, assignments):
        table[label][int(cluster)] += 1
    clusters = sorted({int(c) for c in assignments})
    return {label: {c: counts.get(c, 0) for c in clusters} for label, counts in table.items()}


def contingency_markdown(table: dict[str, dict[int, int]], names: dict[int, str]) -> str:
    clusters = sorted(next(iter(table.values())).keys()) if table else []
    header = "| true category | " + " | ".join(f"cluster {c}" for c in clusters) + " | total |"
    divider = "|---" * (len(clusters) + 2) + "|"
    lines = [header, divider]
    for label, row in table.items():
        total = sum(row.values())
        lines.append(
            f"| {label} | " + " | ".join(str(row[c]) for c in clusters) + f" | {total} |"
        )
    lines.append("")
    lines.append("Cluster names derived from centroid terms (unsupervised):")
    for cluster in clusters:
        lines.append(f"- cluster {cluster}: {names.get(cluster, '')}")
    return "\n".join(lines)


def plot_contingency(table: dict[str, dict[int, int]], path: Path, names: dict[int, str]) -> None:
    labels = list(table.keys())
    clusters = sorted(next(iter(table.values())).keys()) if table else []
    matrix = np.array([[table[label][c] for c in clusters] for label in labels])

    fig, axis = plt.subplots(figsize=(1.6 * len(clusters) + 3, 0.9 * len(labels) + 2.4))
    image = axis.imshow(matrix, cmap="Blues")
    axis.set_xticks(range(len(clusters)))
    axis.set_xticklabels([f"c{c}\n{names.get(c, '')[:22]}" for c in clusters], fontsize=8)
    axis.set_yticks(range(len(labels)))
    axis.set_yticklabels(labels)
    axis.set_xlabel("assigned cluster")
    axis.set_ylabel("true category")
    axis.set_title("Cluster vs true label")
    for i in range(matrix.shape[0]):
        for j in range(matrix.shape[1]):
            axis.text(
                j, i, str(matrix[i, j]), ha="center", va="center",
                color="white" if matrix[i, j] > matrix.max() / 2 else "black", fontsize=9,
            )
    fig.colorbar(image, ax=axis, shrink=0.8, label="documents")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fit, evaluate and persist the clustering model.")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--k", type=int, help="number of clusters (default: number of categories)")
    parser.add_argument("--lsa", action="store_true", help="cluster in the LSA subspace")
    parser.add_argument("--no-save", action="store_true", help="evaluate without persisting")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    settings = config["clustering"]
    random_state = config["project"]["random_state"]

    corpus = Corpus.load(config["paths"]["corpus"])
    if len(corpus) == 0:
        raise SystemExit("corpus is empty -- run `python -m clustering.collect` first")

    analyzer = analyzer_from_config(config)
    k = args.k or len(corpus.label_counts())
    spec = VectoriserSpec(
        name="tfidf-lsa" if args.lsa else "tfidf",
        min_df=settings["vectoriser"]["min_df"],
        max_df=settings["vectoriser"]["max_df"],
        sublinear_tf=settings["vectoriser"]["sublinear_tf"],
        use_idf=settings["vectoriser"]["use_idf"],
        lsa_components=settings["n_components_lsa"] if args.lsa else None,
    )

    model = fit_model(
        texts=corpus.texts,
        analyzer=analyzer,
        spec=spec,
        k=k,
        random_state=random_state,
        n_init=settings["kmeans"]["n_init"],
        max_iter=settings["kmeans"]["max_iter"],
        init=settings["kmeans"]["init"],
        top_terms=settings["top_terms_per_cluster"],
    )

    # Re-derive the training assignments from the fitted model rather than
    # refitting, so the evaluated partition is exactly the persisted one.
    matrix, _ = vectorise(spec, analyzer, corpus.texts)
    fit_matrix = matrix
    if spec.lsa_components and model.svd is not None:
        fit_matrix, _ = apply_lsa(matrix, spec.lsa_components, random_state)
    assignments = model.kmeans.predict(fit_matrix)

    metrics = external_metrics(corpus.labels, assignments)
    metrics["silhouette_cosine"] = float(
        silhouette_score(densify(fit_matrix), assignments, metric=settings["select_k"]["silhouette_metric"])
    )
    table = contingency(corpus.labels, assignments)

    results = Path(config["paths"]["results"])
    figures = Path(config["paths"]["figures"])
    results.mkdir(parents=True, exist_ok=True)
    suffix = "_lsa" if args.lsa else ""

    payload = {
        "k": k,
        "random_state": random_state,
        "documents": len(corpus),
        "features": int(matrix.shape[1]),
        "label_counts": corpus.label_counts(),
        "representation": spec.describe(),
        "analyzer": analyzer.describe(),
        "metrics": metrics,
        "contingency": {label: {str(c): n for c, n in row.items()} for label, row in table.items()},
        "cluster_terms": {str(c): terms for c, terms in model.cluster_terms.items()},
        "cluster_names": {str(c): name for c, name in model.cluster_names.items()},
        "cluster_sizes": {str(c): int(n) for c, n in Counter(int(a) for a in assignments).items()},
    }
    (results / f"evaluation{suffix}.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (results / f"contingency{suffix}.md").write_text(
        contingency_markdown(table, model.cluster_names), encoding="utf-8"
    )
    plot_contingency(table, figures / f"contingency{suffix}.png", model.cluster_names)

    if not args.no_save:
        model.metadata = {"metrics": metrics}
        saved = model.save(config["paths"]["models"])
        print(f"model saved: {saved}")

    print(f"\nk={k}  documents={len(corpus)}  features={matrix.shape[1]}  random_state={random_state}")
    print("\n=== external evaluation (labels never seen by the model) ===")
    for name, value in metrics.items():
        print(f"  {name:<32} {value:.4f}")
    print("\n=== contingency ===")
    print(contingency_markdown(table, model.cluster_names))
    print("\n=== top terms per centroid ===")
    for cluster, terms in sorted(model.cluster_terms.items()):
        print(f"  cluster {cluster}: {', '.join(terms)}")
    print(f"\nfigure: {figures / f'contingency{suffix}.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
