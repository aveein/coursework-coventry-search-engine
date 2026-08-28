"""Document sources for the Task 2 corpus, and the policy gate in front of them.

Three collectors are provided and only one of them is expected to run.

* ``WikinewsCollector`` is the working source. English Wikinews is licensed
  CC BY 2.5 and its robots.txt permits ``/wiki/`` while disallowing ``/w/`` and
  ``/api/``, so the collection is built by reading category pages and articles
  as a browser would, and the MediaWiki API is never touched.

* ``BBCRssCollector`` is implemented and then refused at runtime. The assignment
  brief suggests BBC News as a source "but make sure you preserve their
  copyrights and terms of use"; the BBC's own robots.txt states, in prose that no
  parser reads, that datasets may not be created from its content. Those two
  instructions cannot both be satisfied, and the collector exists so that the
  refusal is demonstrated by the running system rather than merely asserted in
  the report.

* ``ManualCollector`` loads hand-collected documents from a CSV or JSONL file,
  which is the fallback the brief explicitly permits.
"""

from __future__ import annotations

import csv
import json
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Protocol
from urllib.parse import quote, unquote, urljoin

from bs4 import BeautifulSoup

from crawler.fetcher import Fetcher
from crawler.robots import RobotsUnavailable

from .corpus import Corpus, Document, Provenance

__all__ = ["WikinewsCollector", "BBCRssCollector", "ManualCollector", "SourceRefused"]

# Headings after which an article's prose stops and its apparatus begins.
_APPARATUS_HEADINGS = {"sources", "related news", "external links", "related articles", "references"}

# MediaWiki namespaces that are site structure rather than articles.
_NAMESPACES = ("category:", "portal:", "template:", "wikinews:", "help:", "file:", "user:", "talk:")


def _is_namespaced(title: str) -> bool:
    return title.lower().startswith(_NAMESPACES)


def _category_label(paths: str | list[str]) -> str:
    """Human-readable record of which category pages a document came from."""
    return paths if isinstance(paths, str) else "; ".join(paths)


class SourceRefused(RuntimeError):
    """Raised when a source's stated terms prohibit building a dataset from it."""


class Collector(Protocol):
    name: str

    def collect(self, corpus: Corpus) -> Corpus: ...


# ---------------------------------------------------------------------------
# Wikinews
# ---------------------------------------------------------------------------


@dataclass
class WikinewsCollector:
    """Collect labelled articles from Wikinews category pages.

    Category assignment on Wikinews is many-to-many: an article about a games
    console launch appears under both "Culture and entertainment" and "Economy
    and business". Such articles are *excluded* rather than assigned to whichever
    category happened to be read first, because a document with two true labels
    makes the external evaluation meaningless -- no clustering could place it
    correctly, and counting it as an error would understate the model.
    """

    fetcher: Fetcher
    base_url: str
    categories: dict[str, str]
    licence: str
    licence_url: str
    max_per_category: int
    candidate_multiplier: float
    min_tokens: int
    analyzer: object
    subcategory_pages: int = 0
    random_seed: int = 42
    name: str = "Wikinews"

    def collect(self, corpus: Corpus) -> Corpus:
        members = {label: self._candidates(path) for label, path in self.categories.items()}
        for label, titles in members.items():
            self.fetcher.log.event("category_read", label=label, candidates=len(titles))

        ambiguous = self._ambiguous_titles(members)
        self.fetcher.log.event(
            "ambiguous_excluded",
            count=len(ambiguous),
            note="titles appearing under more than one target category",
        )

        for label, titles in members.items():
            kept = 0
            budget = int(self.max_per_category * self.candidate_multiplier)
            for title in titles[:budget]:
                if kept >= self.max_per_category:
                    break
                if title in ambiguous:
                    continue
                article = self._fetch_article(title, label)
                if article is None:
                    continue
                document, provenance = article
                corpus.add(document, provenance)
                kept += 1
            self.fetcher.log.event("category_collected", label=label, kept=kept)
        return corpus

    # -- category pages ----------------------------------------------------

    def _candidates(self, category_paths: str | list[str]) -> list[str]:
        """Candidate article titles for one label, drawn from several pages.

        WHY not simply the top category page. A MediaWiki category page lists
        only its first ~200 members, alphabetically, and its "next page" control
        links to ``/w/index.php`` -- which this host's robots.txt disallows, so
        pagination is unavailable to a compliant crawler. Taking that first page
        alone samples an *alphabetical window* rather than a topic: an early run
        of this collector filled the economics bucket with "Air Berlin", "Air
        Moldova" and "Air Pacific", and k-means duly discovered an airline
        cluster that was an artefact of the sampling, not a property of the
        subject.

        Reading the subcategory pages listed on the same (permitted) page draws
        from several different alphabetical windows and several narrower topics,
        which removes that bias without touching a disallowed route. Candidates
        are then shuffled with a fixed seed so selection is neither alphabetical
        nor irreproducible.
        """
        paths = [category_paths] if isinstance(category_paths, str) else list(category_paths)
        titles: list[str] = []
        followed = 0
        for path in paths:
            found, subcategories = self._read_category(path)
            titles.extend(found)
            for subcategory in subcategories[: self.subcategory_pages]:
                more, _ = self._read_category(subcategory)
                titles.extend(more)
                followed += 1

        unique = list(dict.fromkeys(titles))
        random.Random(self.random_seed).shuffle(unique)
        self.fetcher.log.event(
            "candidates_pooled",
            categories=len(paths),
            subcategories_read=followed,
            unique_candidates=len(unique),
        )
        return unique

    def _read_category(self, category_path: str) -> tuple[list[str], list[str]]:
        """Return (article titles, subcategory paths) from one category page."""
        url = urljoin(self.base_url, "/wiki/" + quote(category_path, safe="/:()',!$&*+=@~-"))
        result = self.fetcher.get(url, base_url=self.base_url)
        if not result.ok or result.text is None:
            self.fetcher.log.event("category_unavailable", url=url, reason=result.reason)
            return [], []

        soup = BeautifulSoup(result.text, "lxml")

        titles: list[str] = []
        pages = soup.select_one("div#mw-pages")
        if pages is not None:
            for anchor in pages.select("div.mw-category a[href^='/wiki/']"):
                title = unquote(anchor.get("href", "")[len("/wiki/") :])
                # Namespaced entries (Category:, Portal:, Template:) are
                # structure, not articles.
                if _is_namespaced(title):
                    continue
                titles.append(title)

        subcategories: list[str] = []
        subcategory_block = soup.select_one("div#mw-subcategories")
        if subcategory_block is not None:
            for anchor in subcategory_block.select("a[href^='/wiki/Category:']"):
                subcategories.append(unquote(anchor.get("href", "")[len("/wiki/") :]))

        return titles, subcategories

    @staticmethod
    def _ambiguous_titles(members: dict[str, list[str]]) -> set[str]:
        seen: dict[str, int] = {}
        for titles in members.values():
            for title in set(titles):
                seen[title] = seen.get(title, 0) + 1
        return {title for title, count in seen.items() if count > 1}

    # -- articles ----------------------------------------------------------

    def _fetch_article(self, title: str, label: str) -> tuple[Document, Provenance] | None:
        url = urljoin(self.base_url, "/wiki/" + quote(title, safe="/:()',!$&*+=@~-"))
        result = self.fetcher.get(url, base_url=self.base_url)
        if not result.ok or result.text is None:
            return None

        soup = BeautifulSoup(result.text, "lxml")
        root = soup.select_one("div.mw-parser-output")
        if root is None:
            return None

        published = ""
        date_node = root.select_one(".published")
        if date_node is not None:
            published = date_node.get_text(" ", strip=True)

        text = self._extract_prose(root, published)
        if len(self.analyzer(text)) < self.min_tokens:  # type: ignore[operator]
            self.fetcher.log.count("too_short")
            return None

        display_title = title.replace("_", " ")
        doc_id = f"wikinews:{title}"
        document = Document(doc_id=doc_id, text=text, label=label, title=display_title)
        provenance = Provenance(
            doc_id=doc_id,
            url=url,
            title=display_title,
            category=_category_label(self.categories[label]),
            label=label,
            source=self.name,
            licence=self.licence,
            licence_url=self.licence_url,
            accessed_utc=Provenance.now(),
            published=published,
            character_count=len(text),
        )
        return document, provenance

    @staticmethod
    def _extract_prose(root, published: str) -> str:
        """Article body only: no infoboxes, images, social widgets or apparatus.

        Stopping at the "Sources"/"Related news" headings matters for clustering
        rather than for tidiness: those sections are lists of outlet names and
        headlines, and leaving them in would let a cluster form around the
        vocabulary of citation rather than the vocabulary of subject matter.
        """
        parts: list[str] = []
        for child in root.find_all(recursive=False):
            classes = set(child.get("class") or ())
            if "mw-heading" in classes:
                heading = child.get_text(" ", strip=True).lower()
                if any(marker in heading for marker in _APPARATUS_HEADINGS):
                    break
                continue
            if child.name != "p":
                continue
            if "published" in classes or child.select_one(".published") is not None:
                continue
            paragraph = child.get_text(" ", strip=True)
            if not paragraph or paragraph == published:
                continue
            parts.append(paragraph)
        text = " ".join(parts)
        return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------------
# BBC -- implemented, and refused
# ---------------------------------------------------------------------------


@dataclass
class BBCRssCollector:
    """Would collect BBC News RSS items; refuses on the basis of the BBC's terms.

    The refusal is derived at runtime from the live robots.txt rather than
    hardcoded, so the report can state that the system consulted the source's
    own published policy and was turned away by it. If the BBC changed that
    policy, this collector would start working without a code change.
    """

    fetcher: Fetcher
    feeds: dict[str, str]
    base_url: str = "https://www.bbc.co.uk"
    name: str = "BBC News"

    def collect(self, corpus: Corpus) -> Corpus:
        try:
            policy = self.fetcher.policy_for(self.base_url)
        except RobotsUnavailable as error:
            raise SourceRefused(f"{self.name}: robots.txt unavailable, failing closed ({error})")

        decision = policy.may_fetch(urljoin(self.base_url, "/news"))
        if not decision.allowed:
            self.fetcher.log.event(
                "source_refused",
                source=self.name,
                reason=decision.reason,
                channel=decision.source,
            )
            raise SourceRefused(f"{self.name}: {decision.reason}")

        # Reached only if the BBC's stated policy changes.
        self.fetcher.log.event("source_permitted", source=self.name)
        raise SourceRefused(
            f"{self.name}: policy now permits collection, but the collector is left disabled "
            "pending a human decision"
        )


# ---------------------------------------------------------------------------
# Manual paste fallback
# ---------------------------------------------------------------------------


@dataclass
class ManualCollector:
    """Load hand-collected documents from CSV or JSONL.

    Expected columns/keys: ``text``, ``label``, and optionally ``title``,
    ``url``, ``source``, ``licence``. The brief permits manual copy-paste
    collection, and this keeps such documents inside the same provenance
    discipline as automatically collected ones.
    """

    path: Path
    name: str = "manual"

    def collect(self, corpus: Corpus) -> Corpus:
        rows = self._read_rows()
        for index, row in enumerate(rows):
            text = (row.get("text") or "").strip()
            label = (row.get("label") or "").strip()
            if not text or not label:
                continue
            doc_id = row.get("doc_id") or f"manual:{index}"
            corpus.add(
                Document(
                    doc_id=doc_id,
                    text=text,
                    label=label,
                    title=row.get("title", ""),
                ),
                Provenance(
                    doc_id=doc_id,
                    url=row.get("url", ""),
                    title=row.get("title", ""),
                    category=row.get("category", label),
                    label=label,
                    source=row.get("source", self.name),
                    licence=row.get("licence", "see source"),
                    licence_url=row.get("licence_url", ""),
                    accessed_utc=row.get("accessed_utc") or Provenance.now(),
                    character_count=len(text),
                ),
            )
        return corpus

    def _read_rows(self) -> Iterable[dict]:
        if self.path.suffix == ".jsonl":
            with self.path.open(encoding="utf-8") as handle:
                return [json.loads(line) for line in handle if line.strip()]
        with self.path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
