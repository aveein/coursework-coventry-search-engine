"""Tests for the inverted index: structure, phrase support, incremental update."""

from __future__ import annotations

import json

import pytest
import yaml

from indexer.build_index import fields_for, fingerprint
from indexer.inverted_index import InvertedIndex
from indexer.preprocess import analyzer_from_config

CONFIG = yaml.safe_load(open("config.yaml", encoding="utf-8"))


def analyzer():
    return analyzer_from_config(CONFIG)


def sample_index() -> InvertedIndex:
    index = InvertedIndex(analyzer())
    index.add_document(
        "doc-a",
        {
            "title": "Community health in machine learning research",
            "abstract": "Health outcomes improve when community nurses use machine learning.",
            "authors": "Alice Smith",
            "keywords": "Centre for Healthcare and Community Transformation",
        },
        {"title": "Community health in machine learning research", "url": "https://example/a"},
    )
    index.add_document(
        "doc-b",
        {
            "title": "Learning outcomes for the machine shop",
            "abstract": "A machine in the shop; learning is incidental.",
            "authors": "Bob Jones",
            "keywords": "",
        },
        {"title": "Learning outcomes for the machine shop", "url": "https://example/b"},
    )
    return index


# -- structure ---------------------------------------------------------------


def test_known_term_returns_the_expected_postings():
    """The core data structure, asserted directly rather than through a ranker."""
    index = sample_index()
    postings = index.postings_for(analyzer()("health")[0], "title")

    assert postings is not None
    assert postings.document_frequency == 1
    assert set(postings.postings) == {"doc-a"}
    assert postings.postings["doc-a"].term_frequency == 1
    assert postings.postings["doc-a"].positions == [1]


def test_term_frequency_and_positions_accumulate():
    index = InvertedIndex(analyzer())
    index.add_document("d", {"abstract": "health data health policy health"}, {})
    entry = index.postings_for(analyzer()("health")[0], "abstract")
    assert entry.postings["d"].term_frequency == 3
    assert entry.postings["d"].positions == [0, 2, 4]


def test_positions_are_over_surviving_tokens_not_raw_text():
    """Stopwords are removed before positions are assigned, so adjacency is
    adjacency in the analysed stream."""
    index = InvertedIndex(analyzer())
    index.add_document("d", {"title": "centre for community transformation"}, {})
    a = analyzer()
    centre = index.postings_for(a("centre")[0], "title").postings["d"].positions[0]
    community = index.postings_for(a("community")[0], "title").postings["d"].positions[0]
    assert community == centre + 1


def test_statistics_report_the_numbers_the_report_quotes():
    stats = sample_index().statistics()
    assert stats["documents"] == 2
    assert stats["vocabulary"] > 0
    assert stats["postings"] >= stats["vocabulary"]
    assert stats["positions"] >= stats["postings"]


# -- persistence -------------------------------------------------------------


def test_index_round_trips_through_disk(tmp_path):
    index = sample_index()
    path = index.save(tmp_path / "index.json")
    reloaded = InvertedIndex.load(path, analyzer())

    assert reloaded.document_count == index.document_count
    assert reloaded.vocabulary() == index.vocabulary()
    term = analyzer()("machine")[0]
    assert (
        reloaded.postings_for(term, "title").postings["doc-a"].positions
        == index.postings_for(term, "title").postings["doc-a"].positions
    )


def test_index_refuses_to_load_under_a_different_analyzer(tmp_path):
    """A mismatched pipeline means query terms cannot match document terms --
    the exact failure the shared analyzer exists to prevent, so it is refused."""
    path = sample_index().save(tmp_path / "index.json")
    other = analyzer_from_config(CONFIG, normaliser_override="none")
    with pytest.raises(ValueError, match="different analysis pipeline"):
        InvertedIndex.load(path, other)


# -- incremental update ------------------------------------------------------


def test_reindexing_a_document_does_not_duplicate_it():
    index = sample_index()
    before = index.document_count
    postings_before = len(index.postings_for(analyzer()("machine")[0], "title").postings)

    index.add_document(
        "doc-a",
        {"title": "Community health in machine learning research", "abstract": "", "authors": "", "keywords": ""},
        {"title": "Community health in machine learning research"},
    )

    assert index.document_count == before
    assert len(index.postings_for(analyzer()("machine")[0], "title").postings) == postings_before


def test_reindexing_removes_terms_that_left_the_document():
    """Replacement is delete-then-insert: a term dropped from the title must not
    survive in the postings."""
    index = sample_index()
    a = analyzer()
    assert index.postings_for(a("community")[0], "title") is not None

    index.add_document("doc-a", {"title": "Machine learning research"}, {})
    entry = index.postings_for(a("community")[0], "title")
    assert entry is None or "doc-a" not in entry.postings


def test_removed_document_is_tombstoned_not_forgotten():
    """Without a tombstone, a withdrawn publication is indistinguishable from one
    that has not been crawled yet, and the next run re-adds it."""
    index = sample_index()
    assert index.remove_document("doc-b", tombstone=True) is True
    assert "doc-b" not in index.documents
    assert "doc-b" in index.tombstones
    assert index.document_count == 1


def test_fingerprint_ignores_crawl_metadata_but_not_content():
    """A recrawl returning identical content must be a no-op."""
    record = {"title": "T", "abstract": "A", "year": 2024, "authors": [{"name": "X"}],
              "organisations": ["O"]}
    same_content = dict(record, last_modified="Tue, 19 Aug 2026 00:00:00 GMT")
    changed = dict(record, title="T2")

    assert fingerprint(record) == fingerprint(same_content)
    assert fingerprint(record) != fingerprint(changed)


def test_fields_for_maps_authors_into_a_searchable_field():
    record = {"title": "T", "abstract": "A", "authors": [{"name": "Jane Doe"}],
              "organisations": ["Centre X"], "publication_type": "Article"}
    fields = fields_for(record)
    assert "Jane Doe" in fields["authors"]
    assert "Centre X" in fields["keywords"]
