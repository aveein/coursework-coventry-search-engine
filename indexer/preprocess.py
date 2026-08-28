"""The single text-analysis pipeline used by every part of the system.

WHY this module exists as a shared object rather than as a convention:
the classic failure in a retrieval system is that documents and queries are
analysed by two code paths that agree today and drift apart in a later commit.
When they drift, a query term silently stops matching an identical document
term, and nothing raises an error -- recall just quietly degrades. Routing both
through one callable makes divergence impossible rather than merely unlikely,
and ``tests/test_preprocess.py`` asserts the equality directly.

WHY a class and not a closure: scikit-learn persists the fitted vectoriser with
joblib, and joblib cannot pickle a lambda or a locally-defined function. An
instance whose attributes are all picklable can be handed straight to
``TfidfVectorizer(analyzer=...)`` and survive a save/load cycle, which is what
lets the prediction path reuse the fitted model instead of refitting it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Sequence

__all__ = ["Analyzer", "Token", "build_analyzer", "load_stopwords"]


@dataclass(frozen=True)
class Token:
    """A surface token together with its position in the source text.

    Positions are carried because the Task 1 inverted index stores positional
    postings: without them a phrase query degenerates into a conjunction and
    would match a document containing both terms far apart.
    """

    term: str
    position: int


def load_stopwords(path: str | Path) -> frozenset[str]:
    """Read the vendored stopword list, ignoring ``#`` comment lines.

    WHY vendored rather than ``nltk.corpus.stopwords``: a runtime download makes
    the pipeline depend on network access and on whichever corpus version the
    machine happens to have, so the exact list behind a reported vocabulary size
    would not be recoverable from the repository.
    """
    words: set[str] = set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            words.add(line)
    return frozenset(words)


class Analyzer:
    """Case-folds, tokenises, removes stopwords and normalises morphology.

    The ordering is deliberate. Stopword removal happens *before* stemming
    because the stopword list is a list of surface forms: stemming first would
    turn "does" into "doe", which is not in the list, and the token would
    survive. Length filtering happens after normalisation so that the threshold
    applies to what actually enters the index.
    """

    def __init__(
        self,
        token_pattern: str,
        normaliser: str = "porter",
        stopwords: Iterable[str] = (),
        min_token_length: int = 2,
        remove_stopwords: bool = True,
    ) -> None:
        self._pattern = re.compile(token_pattern)
        self._normaliser_name = normaliser
        self._stopwords = frozenset(stopwords)
        self._min_token_length = min_token_length
        self._remove_stopwords = remove_stopwords
        self._normalise = self._build_normaliser(normaliser)

    # -- construction ------------------------------------------------------

    @staticmethod
    def _build_normaliser(name: str):
        """Return the morphological normaliser, or identity if disabled.

        WHY Porter is the default for this corpus: at ~75 publications (Task 1)
        and a few hundred short news items (Task 2), the binding constraint is
        term-match sparsity, not semantic precision. Porter's aggressive
        conflation ("nursing"/"nurse"/"nurses" -> one posting list) buys recall
        where it is scarce. A WordNet lemmatiser buys precision that a corpus
        this small cannot exploit, and -- crucially -- without a POS tag
        ``WordNetLemmatizer.lemmatize`` defaults to noun and silently no-ops on
        most verbs, so an untagged "lemmatisation" arm mostly measures nothing.
        Both are selectable so the report can quote the vocabulary size of each.
        """
        # Memoised because natural-language token distributions are heavily
        # Zipfian: a few hundred types account for most tokens, so caching turns
        # the per-token cost into a per-type cost. It matters most for WordNet,
        # whose two dictionary lookups per token made a corpus-wide vocabulary
        # comparison take minutes rather than seconds.
        if name == "porter":
            from nltk.stem import PorterStemmer

            stem = PorterStemmer().stem
            return lru_cache(maxsize=100_000)(stem)
        if name == "wordnet":
            from nltk.stem import WordNetLemmatizer

            lemmatiser = WordNetLemmatizer()

            # Verb POS is passed explicitly: see the docstring above for why the
            # noun default makes an untagged lemmatiser close to a no-op.
            @lru_cache(maxsize=100_000)
            def lemmatise(term: str) -> str:
                return lemmatiser.lemmatize(lemmatiser.lemmatize(term), pos="v")

            return lemmatise
        if name == "none":
            return lambda term: term
        raise ValueError(f"unknown normaliser {name!r}; expected porter, wordnet or none")

    # -- the pipeline ------------------------------------------------------

    def tokenise(self, text: str) -> list[Token]:
        """Full pipeline, retaining positions for phrase queries.

        Positions count surviving tokens, not raw ones, so that adjacency in the
        index means adjacency *after* stopword removal. That is the conventional
        choice and it makes "centre for transformation" match "centre
        transformation"; the cost is that a phrase query cannot distinguish
        those two surface forms.
        """
        tokens: list[Token] = []
        position = 0
        for match in self._pattern.finditer(text.lower()):
            term = match.group(0)
            if self._remove_stopwords and term in self._stopwords:
                continue
            term = self._normalise(term)
            if len(term) < self._min_token_length:
                continue
            tokens.append(Token(term=term, position=position))
            position += 1
        return tokens

    def __call__(self, text: str) -> list[str]:
        """Terms only.

        This signature is what ``TfidfVectorizer(analyzer=...)`` expects, which
        is how Task 2's vectoriser is made to use the identical pipeline to
        Task 1's index rather than scikit-learn's own default analyzer.
        """
        return [token.term for token in self.tokenise(text)]

    # -- introspection used by the report ----------------------------------

    @property
    def normaliser_name(self) -> str:
        return self._normaliser_name

    def describe(self) -> dict[str, object]:
        """Configuration summary, so a result can be reported with its settings."""
        return {
            "normaliser": self._normaliser_name,
            "min_token_length": self._min_token_length,
            "remove_stopwords": self._remove_stopwords,
            "stopword_count": len(self._stopwords),
            "token_pattern": self._pattern.pattern,
        }

    # -- pickling ----------------------------------------------------------
    #
    # The memoised normaliser is a closure wrapped in lru_cache, and neither is
    # picklable -- which matters because joblib persists the fitted vectoriser
    # with this analyzer attached to it. Rather than give up either memoisation
    # or persistence, the callable is dropped on the way out and rebuilt from the
    # normaliser's name on the way in. tests/test_preprocess.py pins both halves.

    def __getstate__(self) -> dict:
        state = self.__dict__.copy()
        del state["_normalise"]
        return state

    def __setstate__(self, state: dict) -> None:
        self.__dict__.update(state)
        self._normalise = self._build_normaliser(self._normaliser_name)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Analyzer):
            return NotImplemented
        return self.describe() == other.describe()

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return f"Analyzer({self.describe()})"


@lru_cache(maxsize=8)
def build_analyzer(
    token_pattern: str,
    normaliser: str,
    stopwords_file: str,
    min_token_length: int,
    remove_stopwords: bool,
) -> Analyzer:
    """Cached factory.

    Cached because the stopword file is read from disk and the Porter stemmer is
    stateful-ish to construct; the vectoriser, the indexer and the query parser
    all ask for the same analyzer and should receive the same object.
    """
    stopwords = load_stopwords(stopwords_file) if remove_stopwords else frozenset()
    return Analyzer(
        token_pattern=token_pattern,
        normaliser=normaliser,
        stopwords=stopwords,
        min_token_length=min_token_length,
        remove_stopwords=remove_stopwords,
    )


def analyzer_from_config(config: dict, normaliser_override: str | None = None) -> Analyzer:
    """Build the analyzer described by ``config.yaml``.

    ``normaliser_override`` exists so the stemming/lemmatisation comparison in
    the report can vary one factor while holding every other setting fixed.
    """
    section = config["preprocess"]
    return build_analyzer(
        token_pattern=section["token_pattern"],
        normaliser=normaliser_override or section["normaliser"],
        stopwords_file=section["stopwords_file"],
        min_token_length=section["min_token_length"],
        remove_stopwords=section["remove_stopwords"],
    )


def vocabulary_of(analyzer: Analyzer, documents: Sequence[str]) -> set[str]:
    """Distinct terms produced across a document collection.

    Used to report the vocabulary-compression effect of each normaliser, which
    is the empirical evidence behind the preprocessing section of the report.
    """
    vocabulary: set[str] = set()
    for document in documents:
        vocabulary.update(analyzer(document))
    return vocabulary
