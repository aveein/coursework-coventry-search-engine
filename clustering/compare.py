"""Controlled comparisons: vary one factor, hold everything else fixed.

Each comparison changes exactly one thing between its arms. That is what makes
the difference in the resulting metrics attributable: if the weighting arm also
changed the stemmer, the table would show that two things together did
something, which is not a finding.

Available comparisons and the question each answers:

* ``weighting``  -- does IDF weighting help, or would raw (L2-normalised) counts
  do? Both arms are normalised so the contrast isolates IDF rather than
  confounding it with document length.
* ``stemming``   -- what does Porter's vocabulary compression buy or cost?
* ``lsa``        -- does projecting onto a latent subspace before clustering
  improve the partition, or discard signal?
* ``algorithm``  -- k-means against average-linkage agglomerative clustering with
  a cosine metric: a centroid method against a pairwise-distance method.

    python -m clustering.compare --comparison weighting
    python -m clustering.compare --comparison all
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.metrics import silhouette_score

from indexer.preprocess import analyzer_from_config

from .collect import load_config
from .corpus import Corpus
from .evaluate import external_metrics
from .vectorise import VectoriserSpec, apply_lsa, densify, vectorise

__all__ = ["Arm", "run_comparison", "COMPARISONS"]


@dataclass(frozen=True)
class Arm:
    """One configuration in a comparison."""

    label: str
    spec: VectoriserSpec
    normaliser: str = "porter"
    algorithm: str = "kmeans"


def _arms(comparison: str, settings: dict) -> list[Arm]:
    base = dict(
        min_df=settings["vectoriser"]["min_df"],
        max_df=settings["vectoriser"]["max_df"],
        sublinear_tf=settings["vectoriser"]["sublinear_tf"],
        use_idf=settings["vectoriser"]["use_idf"],
    )
    tfidf = VectoriserSpec(name="tfidf", weighting="tfidf", **base)
    counts = VectoriserSpec(name="counts", weighting="counts", **base)
    lsa = VectoriserSpec(
        name="tfidf+lsa", weighting="tfidf", lsa_components=settings["n_components_lsa"], **base
    )

    if comparison == "weighting":
        return [Arm("TF-IDF", tfidf), Arm("raw counts (L2)", counts)]
    if comparison == "stemming":
        return [Arm("Porter stemming", tfidf, normaliser="porter"),
                Arm("no stemming", tfidf, normaliser="none"),
                Arm("WordNet lemmatisation", tfidf, normaliser="wordnet")]
    if comparison == "lsa":
        return [Arm("TF-IDF (full space)", tfidf), Arm("TF-IDF + LSA", lsa)]
    if comparison == "algorithm":
        return [Arm("k-means", tfidf, algorithm="kmeans"),
                Arm("agglomerative (cosine, average)", tfidf, algorithm="agglomerative")]
    raise ValueError(f"unknown comparison {comparison!r}")


COMPARISONS = ("weighting", "stemming", "lsa", "algorithm")


def run_comparison(comparison: str, config: dict, k: int | None = None) -> dict:
    settings = config["clustering"]
    random_state = config["project"]["random_state"]
    corpus = Corpus.load(config["paths"]["corpus"])
    if len(corpus) == 0:
        raise SystemExit("corpus is empty -- run `python -m clustering.collect` first")
    k = k or len(corpus.label_counts())

    rows: list[dict[str, object]] = []
    for arm in _arms(comparison, settings):
        analyzer = analyzer_from_config(config, normaliser_override=arm.normaliser)
        matrix, _ = vectorise(arm.spec, analyzer, corpus.texts)
        n_features = int(matrix.shape[1])

        fit_matrix = matrix
        if arm.spec.lsa_components:
            fit_matrix, _ = apply_lsa(matrix, arm.spec.lsa_components, random_state)

        if arm.algorithm == "kmeans":
            model = KMeans(
                n_clusters=k,
                random_state=random_state,
                n_init=settings["kmeans"]["n_init"],
                max_iter=settings["kmeans"]["max_iter"],
            )
            assignments = model.fit_predict(fit_matrix)
        else:
            # Agglomerative clustering has no centroid and no predict(); it is
            # included as a contrast in method, not as a deployable model.
            assignments = AgglomerativeClustering(
                n_clusters=k, metric="cosine", linkage="average"
            ).fit_predict(densify(fit_matrix))

        metrics = external_metrics(corpus.labels, np.asarray(assignments))
        metrics["silhouette_cosine"] = float(
            silhouette_score(densify(fit_matrix), assignments, metric="cosine")
        )
        rows.append({"arm": arm.label, "features": n_features, **metrics})

    return {
        "comparison": comparison,
        "k": k,
        "documents": len(corpus),
        "random_state": random_state,
        "rows": rows,
    }


def to_markdown(result: dict) -> str:
    columns = [
        ("arm", "arm", "{}"),
        ("features", "features", "{}"),
        ("adjusted_rand_index", "ARI", "{:.3f}"),
        ("normalised_mutual_information", "NMI", "{:.3f}"),
        ("adjusted_mutual_information", "AMI", "{:.3f}"),
        ("homogeneity", "homog.", "{:.3f}"),
        ("completeness", "compl.", "{:.3f}"),
        ("silhouette_cosine", "silhouette", "{:.3f}"),
    ]
    header = "| " + " | ".join(title for _, title, _ in columns) + " |"
    divider = "|---" * len(columns) + "|"
    lines = [
        f"**Comparison: {result['comparison']}** "
        f"(k={result['k']}, n={result['documents']}, random_state={result['random_state']})",
        "",
        header,
        divider,
    ]
    for row in result["rows"]:
        lines.append(
            "| " + " | ".join(fmt.format(row[key]) for key, _, fmt in columns) + " |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a controlled clustering comparison.")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--comparison", choices=(*COMPARISONS, "all"), default="weighting")
    parser.add_argument("--k", type=int)
    args = parser.parse_args(argv)

    config = load_config(args.config)
    names = COMPARISONS if args.comparison == "all" else (args.comparison,)

    results = Path(config["paths"]["results"])
    results.mkdir(parents=True, exist_ok=True)
    blocks: list[str] = []
    for name in names:
        result = run_comparison(name, config, args.k)
        (results / f"comparison_{name}.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        block = to_markdown(result)
        (results / f"comparison_{name}.md").write_text(block + "\n", encoding="utf-8")
        blocks.append(block)
        print("\n" + block)

    if len(blocks) > 1:
        (results / "comparisons_all.md").write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
        print(
            "\nReport ONE of these as the headline comparison and justify the choice; "
            "the others belong in an appendix or should be dropped."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
