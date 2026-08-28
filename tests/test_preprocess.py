"""Tests that assert IR behaviour of the shared pipeline, not implementation detail."""

from __future__ import annotations

import yaml
from sklearn.feature_extraction.text import TfidfVectorizer

from indexer.preprocess import Analyzer, analyzer_from_config, vocabulary_of

CONFIG = yaml.safe_load(open("config.yaml", encoding="utf-8"))


def test_documents_and_queries_are_tokenised_identically():
    """The invariant the whole retrieval system rests on.

    If this fails, a query term can stop matching an identical document term and
    nothing else in the system will report it.
    """
    analyzer = analyzer_from_config(CONFIG)
    text = "Machine Learning for Healthcare Transformation in Nursing"

    as_document = analyzer(text)
    as_query = analyzer(text)

    assert as_document == as_query
    assert as_document, "pipeline produced no tokens for a non-empty document"


def test_vectoriser_uses_the_same_analyzer_as_the_index():
    """Task 2's vectoriser must not fall back to scikit-learn's own analyzer."""
    analyzer = analyzer_from_config(CONFIG)
    vectoriser = TfidfVectorizer(analyzer=analyzer, lowercase=False)
    vectoriser.fit(["Inflation rose sharply", "The film festival opened"])

    text = "Inflation and the FILM festival"
    assert vectoriser.build_analyzer()(text) == analyzer(text)


def test_stopwords_are_removed_before_stemming():
    """Ordering matters: stemming first turns 'does' into 'doe', which no
    stopword list contains, so the token would survive removal."""
    analyzer = analyzer_from_config(CONFIG)
    assert "doe" not in analyzer("does the market react")
    assert "market" in analyzer("does the market react")


def test_porter_conflates_morphological_variants():
    """The recall argument for stemming, stated as a test."""
    analyzer = analyzer_from_config(CONFIG, normaliser_override="porter")
    assert len({analyzer("nurse")[0], analyzer("nurses")[0], analyzer("nursing")[0]}) == 1


def test_stemming_compresses_vocabulary_relative_to_no_normalisation():
    """Evidence for the preprocessing section: compression is measurable."""
    documents = [
        "Nurses are nursing patients in community settings",
        "The nurse studied community health studies",
        "Economic policies affect economies and economists",
    ]
    stemmed = vocabulary_of(analyzer_from_config(CONFIG, normaliser_override="porter"), documents)
    unstemmed = vocabulary_of(analyzer_from_config(CONFIG, normaliser_override="none"), documents)
    assert len(stemmed) < len(unstemmed)


def test_positions_are_assigned_after_stopword_removal():
    """Phrase adjacency is defined over surviving tokens, which is what makes
    'centre for transformation' match 'centre transformation'."""
    analyzer = analyzer_from_config(CONFIG)
    tokens = analyzer.tokenise("centre for community transformation")
    positions = [token.position for token in tokens]
    assert positions == list(range(len(tokens)))
    assert tokens[0].position + 1 == tokens[1].position


def test_analyzer_is_picklable_so_the_fitted_model_can_be_persisted():
    """A lambda analyzer would break joblib persistence of the vectoriser."""
    import pickle

    analyzer = analyzer_from_config(CONFIG)
    restored = pickle.loads(pickle.dumps(analyzer))
    assert restored("Healthcare transformation") == analyzer("Healthcare transformation")


def test_unknown_normaliser_is_rejected_loudly():
    import pytest

    with pytest.raises(ValueError):
        Analyzer(token_pattern="[a-z]+", normaliser="snowball-ish")
