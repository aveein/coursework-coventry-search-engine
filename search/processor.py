"""The query processor: analyse, retrieve candidates, score, present.

The ranker is selected at query time so the report can compare TF-IDF and BM25F
over an identical query set, with everything else -- analysis, candidate
retrieval, field weights -- held constant. That is what makes any difference in
the results attributable to the weighting model rather than to the plumbing.
"""

from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from indexer.inverted_index import FIELD_NAMES, InvertedIndex
from indexer.preprocess import Analyzer

from .bm25 import BM25FRanker
from .phrase import documents_matching_phrase
from .query import ParsedQuery, parse_query
from .tfidf import TfidfRanker

__all__ = ["SearchResult", "SearchResponse", "QueryProcessor"]


@dataclass
class SearchResult:
    doc_id: str
    score: float
    title: str
    authors: list[dict]
    year: int | None
    url: str
    snippet: str
    publication_type: str = ""


@dataclass
class SearchResponse:
    query: str
    ranker: str
    total: int
    elapsed_ms: float
    results: list[SearchResult] = field(default_factory=list)
    parsed: ParsedQuery | None = None


class QueryProcessor:
    """Ranked retrieval over the inverted index."""

    def __init__(self, index: InvertedIndex, config: dict) -> None:
        self.index = index
        self.analyzer: Analyzer = index.analyzer
        settings = config["search"]
        self.field_weights = dict(settings["field_weights"])
        self.rankers = {
            "tfidf": TfidfRanker(index=index, field_weights=self.field_weights),
            "bm25": BM25FRanker(
                index=index,
                field_weights=self.field_weights,
                field_b=dict(settings["bm25"]["field_b"]),
                k1=settings["bm25"]["k1"],
            ),
        }
        self.default_ranker = settings.get("default_ranker", "bm25")
        self.snippet_length = settings.get("snippet_words", 44)

    # -- retrieval ---------------------------------------------------------

    def _candidates(self, query: ParsedQuery) -> set[str]:
        """Documents that could match, before scoring.

        Free terms are unioned: a document matching any query term is a
        candidate, which is the standard ranked-retrieval assumption. Phrases are
        intersected on top, because a quoted phrase is a constraint the user
        stated explicitly rather than a preference to be traded off.
        """
        candidates: set[str] = set()
        for term in query.terms:
            candidates |= self.index.documents_containing(term)

        for phrase in query.phrases:
            matching = documents_matching_phrase(self.index, phrase)
            candidates = matching if not candidates else candidates & matching
            if not candidates:
                # Union the phrase terms back in only when nothing satisfied the
                # phrase, so a failed phrase returns nothing rather than silently
                # degrading into an OR the user did not ask for.
                return set()
        return candidates

    def search(self, raw_query: str, ranker: str | None = None, limit: int = 20) -> SearchResponse:
        started = time.perf_counter()
        name = ranker if ranker in self.rankers else self.default_ranker
        parsed = parse_query(raw_query, self.analyzer)

        if parsed.is_empty:
            return SearchResponse(query=raw_query, ranker=name, total=0,
                                  elapsed_ms=(time.perf_counter() - started) * 1000,
                                  parsed=parsed)

        candidates = self._candidates(parsed)
        scores = self.rankers[name].score(parsed, candidates)
        ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))

        results = [
            self._present(doc_id, score, parsed) for doc_id, score in ordered[:limit]
        ]
        return SearchResponse(
            query=raw_query,
            ranker=name,
            total=len(ordered),
            elapsed_ms=(time.perf_counter() - started) * 1000,
            results=results,
            parsed=parsed,
        )

    # -- presentation ------------------------------------------------------

    def _present(self, doc_id: str, score: float, parsed: ParsedQuery) -> SearchResult:
        metadata = self.index.documents[doc_id]
        return SearchResult(
            doc_id=doc_id,
            score=round(score, 4),
            title=metadata.get("title", ""),
            authors=metadata.get("authors", []),
            year=metadata.get("year"),
            url=metadata.get("url", ""),
            publication_type=metadata.get("publication_type", ""),
            snippet=self._snippet(metadata, parsed),
        )

    def _snippet(self, metadata: dict, parsed: ParsedQuery) -> str:
        """A window of the abstract centred on the first matching term.

        Showing the first N words regardless of the query is the common
        shortcut and it is unhelpful: the point of a snippet is to let the reader
        see why the document was retrieved.
        """
        text = metadata.get("abstract") or metadata.get("title", "")
        words = text.split()
        if not words:
            return ""
        wanted = set(parsed.all_terms)
        centre = 0
        for position, word in enumerate(words):
            analysed = self.analyzer(word)
            if analysed and analysed[0] in wanted:
                centre = position
                break
        half = self.snippet_length // 2
        start = max(0, centre - half)
        window = words[start:start + self.snippet_length]
        snippet = " ".join(window)
        if start > 0:
            snippet = "… " + snippet
        if start + self.snippet_length < len(words):
            snippet += " …"
        return snippet

    def highlight(self, text: str, parsed: ParsedQuery) -> str:
        """Wrap matched terms in <mark>, comparing analysed forms.

        Highlighting on the raw query string would miss every morphological
        variant the stemmer conflated -- a search for "nursing" would leave
        "nurses" unmarked in a document it actually matched -- so the comparison
        is done on the analysed form of each word.
        """
        wanted = set(parsed.all_terms) if parsed else set()
        if not wanted:
            return html.escape(text)
        out: list[str] = []
        for token in re.split(r"(\W+)", text):
            if not token:
                continue
            analysed = self.analyzer(token)
            if analysed and analysed[0] in wanted:
                out.append(f"<mark>{html.escape(token)}</mark>")
            else:
                out.append(html.escape(token))
        return "".join(out)


def load_processor(config: dict, index_path: Path | None = None) -> QueryProcessor:
    from indexer.preprocess import analyzer_from_config

    analyzer = analyzer_from_config(config)
    path = index_path or Path(config["paths"]["models"]) / "index.json"
    index = InvertedIndex.load(path, analyzer)
    return QueryProcessor(index, config)
