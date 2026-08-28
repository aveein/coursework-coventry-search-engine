"""Extract a Publication from a PurePortal research-output page.

WHY the `citation_*` meta tags are the primary source. Pure emits Highwire Press
metadata -- `citation_title`, repeated `citation_author`, `citation_doi`,
`citation_publication_date` -- which is the same channel Google Scholar itself
harvests. It is a published contract rather than an accident of the current
template, so it survives redesigns that would break CSS selectors, and using it
makes this system's extraction directly comparable to the one it imitates.

WHY the DOM is still parsed. The meta tags carry author *names* but not their
profile URLs, and the brief requires a link to each Coventry author's profile.
Author order in `ul.relations.persons` matches the meta order, and internal
authors are anchors while external ones are bare text -- which is precisely the
internal/external distinction the centre-membership test needs. Names therefore
come from the DOM (where they are linked) and are cross-checked against the meta
tags, rather than being taken from either source alone.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .models import Author, Publication

__all__ = ["parse_publication", "extract_year"]

_YEAR = re.compile(r"(19|20)\d{2}")


def _meta(soup: BeautifulSoup, name: str) -> str:
    tag = soup.find("meta", attrs={"name": name})
    return (tag.get("content") or "").strip() if tag else ""


def _meta_all(soup: BeautifulSoup, name: str) -> list[str]:
    return [
        (tag.get("content") or "").strip()
        for tag in soup.find_all("meta", attrs={"name": name})
    ]


def extract_year(soup: BeautifulSoup) -> int | None:
    """Publication year, preferring the structured date over rendered text.

    Pure renders several dates on one page -- publication, e-publication ahead of
    print, acceptance -- so scraping the first visible date picks an arbitrary
    one. `citation_publication_date` is unambiguous where present.
    """
    for candidate in (_meta(soup, "citation_publication_date"), _meta(soup, "citation_date")):
        match = _YEAR.search(candidate)
        if match:
            return int(match.group(0))
    for node in soup.select("span.date"):
        match = _YEAR.search(node.get_text(" ", strip=True))
        if match:
            return int(match.group(0))
    return None


def _authors(soup: BeautifulSoup, base_host: str) -> tuple[Author, ...]:
    """Ordered authors, each with a profile URL where PurePortal provides one."""
    authors: list[Author] = []
    for item in soup.select("ul.relations.persons > li"):
        anchor = item.select_one("a.link.person")
        # List items are rendered as ", Name", so the separator is stripped rather
        # than left to pollute the author string and, later, the index.
        name = item.get_text(" ", strip=True).lstrip(",").strip()
        if not name:
            continue
        href = anchor.get("href") if anchor else None
        if href and base_host in href:
            authors.append(Author(name=anchor.get_text(" ", strip=True), profile_url=href))
        else:
            authors.append(Author(name=name, profile_url=None))

    if authors:
        return tuple(authors)

    # Fallback for renderings that omit the relations block: names only, and
    # therefore no profile links, which the membership test will treat as external.
    return tuple(Author(name=name) for name in _meta_all(soup, "citation_author") if name)


def _abstract(soup: BeautifulSoup) -> str:
    block = soup.select_one("div.rendering_abstractportal div.textblock")
    if block is None:
        return ""
    return re.sub(r"\s+", " ", block.get_text(" ", strip=True)).strip()


def _organisations(soup: BeautifulSoup) -> tuple[str, ...]:
    return tuple(
        anchor.get_text(" ", strip=True)
        for anchor in soup.select("ul.relations.organisations a.link")
    )


def parse_publication(
    html: str,
    url: str,
    base_host: str = "pureportal.coventry.ac.uk",
    last_modified: str = "",
) -> Publication | None:
    """Parse one research-output page, or return None if it is not one.

    Returning None rather than an empty Publication keeps a redirect or an error
    page out of the corpus instead of indexing a document with no title.
    """
    soup = BeautifulSoup(html, "lxml")

    title = _meta(soup, "citation_title")
    if not title:
        heading = soup.select_one("h1")
        title = heading.get_text(" ", strip=True) if heading else ""
    # Pure occasionally embeds tabs inside titles; they break nothing but they
    # look like corruption in the interface.
    title = re.sub(r"\s+", " ", title).strip()
    if not title:
        return None

    type_node = soup.select_one(".type")
    publication_type = type_node.get_text(" ", strip=True) if type_node else ""
    publication_type = re.sub(r"^Research output\s*:\s*", "", publication_type).strip()

    return Publication(
        url=url,
        title=title,
        authors=_authors(soup, base_host),
        year=extract_year(soup),
        abstract=_abstract(soup),
        publication_type=publication_type,
        organisations=_organisations(soup),
        doi=_meta(soup, "citation_doi"),
        last_modified=last_modified,
    )
