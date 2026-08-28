"""Fitting, persisting and applying the k-means clustering model.

The fitted vectoriser and the fitted k-means are persisted together as one
artefact. Persisting them separately invites the failure where a model is loaded
against a vectoriser fitted on a different corpus: the feature space silently
differs, ``transform`` still succeeds, and every prediction is wrong in a way
nothing reports. Keeping them in one file makes that impossible.

The prediction path never refits. ``transform`` uses the vocabulary and IDF
vector learned at training time, which is the only correct behaviour -- refitting
on a single user-entered document would compute IDF over a corpus of one.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import joblib
import numpy as np
from sklearn.cluster import KMeans

from indexer.preprocess import Analyzer

from .vectorise import VectoriserSpec, apply_lsa, top_terms_per_centroid, vectorise

__all__ = ["ClusterModel", "Prediction", "fit_model"]


@dataclass
class Prediction:
    """A cluster assignment with everything needed to explain it to a user."""

    cluster_id: int
    cluster_name: str
    top_terms: list[str]
    similarities: dict[int, float]
    recognised_terms: list[str]
    unrecognised: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "cluster_id": self.cluster_id,
            "cluster_name": self.cluster_name,
            "top_terms": self.top_terms,
            "similarities": {str(k): round(v, 4) for k, v in self.similarities.items()},
            "recognised_terms": self.recognised_terms,
            "unrecognised": self.unrecognised,
        }


@dataclass
class ClusterModel:
    """Vectoriser + k-means + interpretation, saved and loaded as one unit."""

    vectoriser: object
    kmeans: KMeans
    cluster_terms: dict[int, list[str]]
    cluster_names: dict[int, str]
    spec: VectoriserSpec
    analyzer_description: dict[str, object]
    random_state: int
    svd: object | None = None
    training_size: int = 0
    metadata: dict[str, object] = field(default_factory=dict)

    # -- prediction --------------------------------------------------------

    def predict(self, text: str) -> Prediction:
        """Assign one new document to an existing cluster.

        Cosine similarity to each centroid is reported alongside the winning
        cluster because a hard assignment hides how marginal it was: a document
        0.31/0.30/0.29 similar to three centroids has effectively not been
        classified, and the interface should be able to say so.
        """
        vector = self.vectoriser.transform([text])
        recognised = self._recognised_terms(text)
        if self.svd is not None:
            dense = self.svd.transform(vector)
            norms = np.linalg.norm(dense, axis=1, keepdims=True)
            query = dense / np.where(norms == 0, 1.0, norms)
        else:
            query = vector.toarray()

        centroids = self.kmeans.cluster_centers_
        similarities = _cosine(query[0], centroids)
        cluster_id = int(np.argmax(similarities))
        return Prediction(
            cluster_id=cluster_id,
            cluster_name=self.cluster_names[cluster_id],
            top_terms=self.cluster_terms[cluster_id],
            similarities={int(i): float(s) for i, s in enumerate(similarities)},
            recognised_terms=recognised,
            # If nothing in the document is in the training vocabulary the vector
            # is all-zero and the assignment is arbitrary. Say so rather than
            # returning a confident-looking cluster.
            unrecognised=not recognised,
        )

    def _recognised_terms(self, text: str) -> list[str]:
        vocabulary = getattr(self.vectoriser, "vocabulary_", {})
        analyzer = self.vectoriser.analyzer
        return sorted({term for term in analyzer(text) if term in vocabulary})

    # -- persistence -------------------------------------------------------

    def save(self, directory: str | Path) -> Path:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "cluster_model.joblib"
        joblib.dump(self, path)
        (directory / "cluster_model.json").write_text(
            json.dumps(self.describe(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return path

    @classmethod
    def load(cls, directory: str | Path) -> "ClusterModel":
        return joblib.load(Path(directory) / "cluster_model.joblib")

    def describe(self) -> dict[str, object]:
        return {
            "k": int(self.kmeans.n_clusters),
            "random_state": self.random_state,
            "training_documents": self.training_size,
            "features": int(len(getattr(self.vectoriser, "vocabulary_", {}))),
            "representation": self.spec.describe(),
            "analyzer": self.analyzer_description,
            "cluster_names": {str(k): v for k, v in self.cluster_names.items()},
            "cluster_terms": {str(k): v for k, v in self.cluster_terms.items()},
            "inertia": float(self.kmeans.inertia_),
            **self.metadata,
        }


def _cosine(query: np.ndarray, centroids: np.ndarray) -> np.ndarray:
    query_norm = np.linalg.norm(query)
    centroid_norms = np.linalg.norm(centroids, axis=1)
    denominator = np.where(centroid_norms == 0, 1.0, centroid_norms) * (query_norm or 1.0)
    return (centroids @ query) / denominator


def name_clusters(cluster_terms: dict[int, list[str]], n_terms: int = 3) -> dict[int, str]:
    """Derive a human-readable name for each cluster from its centroid.

    Names come from the centroid's highest-weighted terms and never from the
    ground-truth labels. Clustering is unsupervised and cluster IDs are arbitrary
    -- cluster 0 on one run is not cluster 0 on the next -- so any name that
    consulted the labels would be smuggling supervision into an unsupervised
    result and would make the external evaluation circular.
    """
    return {
        index: " / ".join(terms[:n_terms]) if terms else f"cluster {index}"
        for index, terms in cluster_terms.items()
    }


def fit_model(
    texts: Sequence[str],
    analyzer: Analyzer,
    spec: VectoriserSpec,
    k: int,
    random_state: int,
    n_init: int = 10,
    max_iter: int = 300,
    init: str = "k-means++",
    top_terms: int = 10,
) -> ClusterModel:
    """Fit the vectoriser and k-means, and interpret the resulting centroids.

    ``n_init`` restarts matter more than they look: k-means converges to a local
    minimum of a non-convex objective, and on sparse text the objective surface
    has many. Reporting a single run's partition as "the" clustering would be
    reporting one arbitrary local optimum. ``random_state`` is fixed so that the
    restart sequence -- and therefore every number in the report -- reproduces.
    """
    matrix, vectoriser = vectorise(spec, analyzer, texts)
    features = list(vectoriser.get_feature_names_out())

    svd = None
    fit_matrix = matrix
    if spec.lsa_components:
        fit_matrix, svd = apply_lsa(matrix, spec.lsa_components, random_state)

    kmeans = KMeans(
        n_clusters=k,
        random_state=random_state,
        n_init=n_init,
        max_iter=max_iter,
        init=init,
    )
    kmeans.fit(fit_matrix)

    # When LSA is in play the centroids live in the latent space, so they are
    # projected back to term space before being read as words.
    centroids = (
        svd.inverse_transform(kmeans.cluster_centers_) if svd is not None else kmeans.cluster_centers_
    )
    cluster_terms = top_terms_per_centroid(np.asarray(centroids), features, top_terms)

    return ClusterModel(
        vectoriser=vectoriser,
        kmeans=kmeans,
        cluster_terms=cluster_terms,
        cluster_names=name_clusters(cluster_terms),
        spec=spec,
        analyzer_description=analyzer.describe(),
        random_state=random_state,
        svd=svd,
        training_size=len(texts),
    )
