"""Document representation: TF-IDF over the shared analyzer, plus comparison arms.

The vectoriser is handed ``Analyzer`` directly as its ``analyzer`` callable. That
is the mechanism by which Task 2 is guaranteed to tokenise exactly as Task 1's
index does -- not a promise in the report, but the same object doing the work.
scikit-learn's own default analyzer is never used.

WHY TF-IDF rather than raw counts for clustering: k-means partitions by distance,
and under raw counts the dominant contribution to distance comes from whichever
terms are simply frequent -- which in news prose means the same handful of terms
in every document, in every category. IDF down-weights exactly those terms, so
the geometry starts reflecting what distinguishes documents rather than what they
share. ``compare.py`` measures whether that reasoning survives contact with the
data.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
from scipy import sparse
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.preprocessing import Normalizer

from indexer.preprocess import Analyzer

__all__ = ["VectoriserSpec", "build_vectoriser", "vectorise", "apply_lsa"]


@dataclass(frozen=True)
class VectoriserSpec:
    """A named, fully-specified representation, so results can be attributed."""

    name: str
    weighting: str = "tfidf"  # tfidf | counts
    min_df: int = 2
    max_df: float = 0.5
    sublinear_tf: bool = True
    use_idf: bool = True
    lsa_components: int | None = None

    def describe(self) -> dict[str, object]:
        return {
            "name": self.name,
            "weighting": self.weighting,
            "min_df": self.min_df,
            "max_df": self.max_df,
            "sublinear_tf": self.sublinear_tf,
            "use_idf": self.use_idf,
            "lsa_components": self.lsa_components,
        }


def build_vectoriser(spec: VectoriserSpec, analyzer: Analyzer):
    """Construct the vectoriser described by ``spec``.

    ``min_df=2`` removes terms occurring in a single document. Such a term cannot
    help partition the collection -- it can only pull one document away from
    everything else -- and in a corpus of a few hundred short items they are the
    majority of the vocabulary, so keeping them inflates dimensionality for no
    discriminative gain. ``max_df=0.5`` removes the opposite failure: terms
    present in over half the corpus act as corpus-specific stopwords that the
    general stopword list could not anticipate.
    """
    common = {
        "analyzer": analyzer,
        "min_df": spec.min_df,
        "max_df": spec.max_df,
        "lowercase": False,  # the analyzer already case-folds; doing it twice is a silent no-op
    }
    if spec.weighting == "counts":
        return CountVectorizer(**common)
    if spec.weighting == "tfidf":
        return TfidfVectorizer(
            sublinear_tf=spec.sublinear_tf,
            use_idf=spec.use_idf,
            norm="l2",  # see vectorise() for why L2 matters to k-means
            **common,
        )
    raise ValueError(f"unknown weighting {spec.weighting!r}")


def vectorise(spec: VectoriserSpec, analyzer: Analyzer, texts: Sequence[str]):
    """Fit and transform, returning the matrix and the fitted vectoriser.

    L2 normalisation is not cosmetic here. k-means minimises squared Euclidean
    distance, but the natural similarity for bag-of-words vectors is cosine.
    On L2-normalised vectors the two are monotonically related --
    ||a-b||^2 = 2(1 - cos(a,b)) -- so Euclidean k-means on normalised TF-IDF is
    equivalent to spherical k-means up to the choice of centroid update. Without
    normalisation, document length would dominate the partition and the clusters
    would separate long articles from short ones.
    """
    vectoriser = build_vectoriser(spec, analyzer)
    matrix = vectoriser.fit_transform(texts)
    if spec.weighting == "counts":
        # Normalise the counts arm too, so the comparison isolates the effect of
        # IDF weighting rather than confounding it with a length effect.
        matrix = Normalizer(copy=False).fit_transform(matrix)
    return matrix, vectoriser


def apply_lsa(matrix, n_components: int, random_state: int):
    """Project onto a truncated-SVD subspace and re-normalise.

    WHY this is a meaningful comparison arm rather than a speed trick: TF-IDF
    space is very high-dimensional and extremely sparse, and in that regime
    distances between points concentrate -- the ratio between the nearest and
    furthest neighbour of a point tends towards one, which is precisely the
    signal k-means relies on. LSA projects onto the directions of greatest
    variance, which both restores distance contrast and lets documents that share
    no literal terms but occupy the same latent topic fall near each other.
    Re-normalising afterwards preserves the cosine/Euclidean equivalence above.
    """
    n_components = min(n_components, min(matrix.shape) - 1)
    svd = TruncatedSVD(n_components=n_components, random_state=random_state)
    reduced = svd.fit_transform(matrix)
    reduced = Normalizer(copy=False).fit_transform(reduced)
    return reduced, svd


def top_terms_per_centroid(
    centroids: np.ndarray,
    feature_names: Sequence[str],
    n_terms: int,
) -> dict[int, list[str]]:
    """Highest-weighted terms of each centroid.

    A centroid is the mean of its members' vectors, so its largest components are
    the terms that are simultaneously frequent within the cluster and rare
    outside it. Reading them is how an unsupervised partition is interpreted --
    and it is the only interpretation available that does not consult the labels.
    """
    order = np.asarray(centroids).argsort(axis=1)[:, ::-1]
    return {
        index: [feature_names[j] for j in order[index, :n_terms]]
        for index in range(centroids.shape[0])
    }


def densify(matrix):
    """Return a dense array, since silhouette with a cosine metric needs one."""
    return matrix.toarray() if sparse.issparse(matrix) else np.asarray(matrix)
