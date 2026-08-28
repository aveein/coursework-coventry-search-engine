"""Query parsing: the same analysis the documents received, plus phrase syntax.

The analyzer is shared with the index rather than reimplemented, so a query term
cannot fail to match an identical document term through a difference in
tokenisation. What the query layer adds is structure the index does not need:
which terms were quoted together, and must therefore appear adjacently.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from indexer.preprocess import Analyzer

__all__ = ["ParsedQuery", "parse_query"]

_QUOTED = re.compile(r'"([^"]*)"')


@dataclass
class ParsedQuery:
    """A user query reduced to analysed terms and analysed phrases."""

    raw: str
    terms: list[str] = field(default_factory=list)
    phrases: list[list[str]] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.terms and not self.phrases

    @property
    def all_terms(self) -> list[str]:
        """Every term to be scored, phrase members included.

        Phrase terms are scored as ordinary terms as well as being checked for
        adjacency: a document that satisfies the phrase should also receive the
        weight of the terms in it, otherwise quoting a phrase would reduce its
        contribution to the ranking.
        """
        combined = list(self.terms)
        for phrase in self.phrases:
            combined.extend(phrase)
        return combined


def parse_query(raw: str, analyzer: Analyzer) -> ParsedQuery:
    """Split quoted phrases from free terms, then analyse both identically."""
    phrases: list[list[str]] = []

    def capture(match: re.Match) -> str:
        analysed = analyzer(match.group(1))
        # A single-word "phrase" carries no adjacency constraint, so it is
        # demoted to an ordinary term rather than kept as a phrase of length one.
        if len(analysed) > 1:
            phrases.append(analysed)
            return " "
        return match.group(1)

    remainder = _QUOTED.sub(capture, raw)
    return ParsedQuery(raw=raw, terms=analyzer(remainder), phrases=phrases)
