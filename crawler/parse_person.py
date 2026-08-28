"""Extract a PersonProfile from a PurePortal person page.

The profile is what establishes centre membership. Matching on affiliation
*links* rather than on the organisation's display name is deliberate: names are
edited, translated and abbreviated, whereas the slug in the URL is Pure's own
identifier and is what the organisation page itself is served under.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .models import PersonProfile

__all__ = ["parse_person"]


def _slug(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1]


def parse_person(html: str, url: str, base_host: str = "pureportal.coventry.ac.uk") -> PersonProfile | None:
    soup = BeautifulSoup(html, "lxml")

    heading = soup.select_one("h1")
    name = heading.get_text(" ", strip=True) if heading else ""
    if not name:
        return None

    organisation_slugs: list[str] = []
    organisation_names: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        # Absolute links only: the site navigation contains a relative
        # /en/organisations/ link on every page, which is a menu item rather
        # than an affiliation.
        if base_host in href and "/en/organisations/" in href:
            slug = _slug(href)
            if slug and slug not in organisation_slugs:
                organisation_slugs.append(slug)
                organisation_names.append(anchor.get_text(" ", strip=True))

    publications: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor["href"]
        if base_host in href and "/en/publications/" in href:
            clean = href.split("?")[0]
            if clean not in publications:
                publications.append(clean)

    return PersonProfile(
        url=url,
        name=re.sub(r"\s+", " ", name).strip(),
        organisation_slugs=tuple(organisation_slugs),
        organisation_names=tuple(organisation_names),
        publication_urls=tuple(publications),
    )
