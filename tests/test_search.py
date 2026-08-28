"""Tests for query parsing, phrase matching and the two rankers."""

from __future__ import annotations

import yaml

from indexer.inverted_index import InvertedIndex
from indexer.preprocess import analyzer_from_config
from search.phrase import documents_matching_phrase, phrase_matches
from search.processor import QueryProcessor
from search.query import parse_query

CONFIG = yaml.safe_load(open("config.yaml", encoding="utf-8"))


def analyzer():
    return analyzer_from_config(CONFIG)


def build() -> QueryProcessor:
    index = InvertedIndex(analyzer())
    index.add_document(
        "adjacent",
        {"title": "Machine learning for community health",
         "abstract": "We apply machine learning to nursing data.",
         "authors": "Alice Smith", "keywords": ""},
        {"title": "Machine learning for community health", "url": "https://example/adjacent",
         "authors": [{"name": "Alice Smith", "profile_url": "https://example/p/alice"}],
         "year": 2024, "abstract": "We apply machine learning to nursing data."},
    )
    index.add_document(
        "separated",
        {"title": "Learning outcomes in the machine shop",
         "abstract": "A machine sits in the shop; learning happens elsewhere.",
         "authors": "Bob Jones", "keywords": ""},
        {"title": "Learning outcomes in the machine shop", "url": "https://example/separated",
         "authors": [{"name": "Bob Jones", "profile_url": None}], "year": 2020,
         "abstract": "A machine sits in the shop; learning happens elsewhere."},
    )
    index.add_document(
        "author-only",
        {"title": "Coastal erosion modelling", "abstract": "Sediment transport.",
         "authors": "Machine Learning", "keywords": ""},
        {"title": "Coastal erosion modelling", "url": "https://example/author",
         "authors": [{"name": "Machine Learning", "profile_url": None}], "year": 2019,
         "abstract": "Sediment transport."},
    )
    return QueryProcessor(index, CONFIG)


# -- query parsing -----------------------------------------------------------


def test_quoted_phrase_is_separated_from_free_terms():
    parsed = parse_query('"machine learning" community', analyzer())
    assert len(parsed.phrases) == 1
    assert parsed.phrases[0] == analyzer()("machine learning")
    assert analyzer()("community")[0] in parsed.terms


def test_single_word_quotes_are_not_treated_as_a_phrase():
    """A one-word phrase carries no adjacency constraint."""
    parsed = parse_query('"health"', analyzer())
    assert parsed.phrases == []
    assert parsed.terms == analyzer()("health")


def test_queries_are_analysed_by_the_same_pipeline_as_documents():
    a = analyzer()
    assert parse_query("Nursing Communities", a).terms == a("Nursing Communities")


# -- phrase matching ---------------------------------------------------------


def test_phrase_rejects_a_document_with_both_terms_non_adjacent():
    """The reason positions are stored at all."""
    processor = build()
    phrase = analyzer()("machine learning")

    assert phrase_matches(processor.index, phrase, "adjacent", "title") is True
    assert phrase_matches(processor.index, phrase, "separated", "title") is False
    # Both terms are present in the rejected document, so this is not a
    # vocabulary miss -- it is genuinely an adjacency decision.
    assert "separated" in processor.index.documents_containing(phrase[0])
    assert "separated" in processor.index.documents_containing(phrase[1])


def test_documents_matching_phrase_excludes_the_non_adjacent_document():
    processor = build()
    matching = documents_matching_phrase(processor.index, analyzer()("machine learning"))
    assert "adjacent" in matching
    assert "separated" not in matching


def test_failed_phrase_returns_nothing_rather_than_degrading_to_or():
    processor = build()
    response = processor.search('"sediment machine"')
    assert response.total == 0


# -- ranking -----------------------------------------------------------------


def test_both_rankers_are_available_and_switchable():
    processor = build()
    for name in ("tfidf", "bm25"):
        response = processor.search("machine learning", ranker=name)
        assert response.ranker == name
        assert response.total > 0


def test_title_match_outranks_author_match():
    """The field-weighting claim, asserted rather than asserted about."""
    processor = build()
    for name in ("tfidf", "bm25"):
        ranked = [r.doc_id for r in processor.search("machine learning", ranker=name).results]
        assert ranked.index("adjacent") < ranked.index("author-only"), name


def test_phrase_query_narrows_the_result_set():
    processor = build()
    free = processor.search("machine learning").total
    quoted = processor.search('"machine learning"').total
    assert quoted < free


def test_results_carry_author_profile_links_for_internal_authors():
    processor = build()
    top = processor.search("machine learning").results[0]
    assert top.url
    assert any(a.get("profile_url") for a in top.authors)


def test_highlighting_matches_morphological_variants():
    """Highlighting on the raw query would miss what the stemmer conflated."""
    processor = build()
    parsed = parse_query("nurse", analyzer())
    marked = processor.highlight("We apply machine learning to nursing data.", parsed)
    assert "<mark>nursing</mark>" in marked


def test_empty_query_returns_no_results_without_error():
    response = build().search("   ")
    assert response.total == 0
    assert response.results == []
