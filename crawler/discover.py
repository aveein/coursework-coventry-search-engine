"""Enumerate the centre's members and their outputs.

WHY this is harder than reading the organisation's own listing pages. Those
listings -- `<org>/persons/` and `<org>/publications/` -- return HTTP 403 with a
`cf-mitigated: challenge` header: a bot-management interstitial, not a
User-Agent rejection, since detail pages under the same host are served to the
same client without complaint. Rather than defeat that control, enumeration is
rebuilt from two routes the host publishes openly:

1. `sitemap/persons.xml`, which robots.txt advertises, lists every person page on
   the portal. Each is fetched and kept only if its profile links to the target
   organisation, giving the member set exactly.
2. Each member's own profile lists their research outputs, whose union is the
   candidate publication set.

The cost is honesty about scale: the sitemap is university-wide, so the member
set is found by filtering roughly a thousand profiles rather than reading one
listing page. At the mandated five-second crawl delay that is a slow run, which
is why the member set is checkpointed to disk as it is built.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterator

from .fetcher import Fetcher
from .models import PersonProfile
from .parse_person import parse_person

__all__ = ["sitemap_person_urls", "discover_members", "publication_urls_for"]

_LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.IGNORECASE)


def _locs(xml: str) -> list[str]:
    return _LOC.findall(xml)


def sitemap_person_urls(fetcher: Fetcher, base_url: str) -> list[str]:
    """Every person URL the portal advertises, via the sitemap index."""
    index = fetcher.get(f"{base_url}/sitemap.xml", base_url=base_url)
    if not index.ok or index.text is None:
        fetcher.log.event("sitemap_unavailable", url=f"{base_url}/sitemap.xml")
        return []

    shards = [loc for loc in _locs(index.text) if "persons" in loc]
    fetcher.log.event("sitemap_index_read", person_shards=len(shards))

    urls: list[str] = []
    for shard in shards:
        result = fetcher.get(shard, base_url=base_url)
        if result.ok and result.text is not None:
            found = [loc for loc in _locs(result.text) if "/en/persons/" in loc]
            urls.extend(found)
            fetcher.log.event("sitemap_shard_read", url=shard, urls=len(found))
    # dict.fromkeys keeps sitemap order, which makes a partial run reproducible.
    return list(dict.fromkeys(urls))


def discover_members(
    fetcher: Fetcher,
    base_url: str,
    organisation_slug: str,
    checkpoint: Path | None = None,
    limit: int | None = None,
) -> list[PersonProfile]:
    """Fetch every profile and keep those affiliated to the organisation.

    ``checkpoint`` is written after every match so an interrupted run -- and at
    five seconds per profile a full pass takes well over an hour -- does not have
    to start again.
    """
    urls = sitemap_person_urls(fetcher, base_url)
    if limit is not None:
        urls = urls[:limit]
    fetcher.log.event("person_enumeration_started", candidates=len(urls))

    members: list[PersonProfile] = []
    for position, url in enumerate(urls, start=1):
        result = fetcher.get(url, base_url=base_url)
        if not result.ok or result.text is None:
            continue
        profile = parse_person(result.text, url)
        if profile is None:
            continue
        if profile.belongs_to(organisation_slug):
            members.append(profile)
            fetcher.log.event(
                "member_found",
                name=profile.name,
                slug=profile.slug,
                outputs_linked=len(profile.publication_urls),
            )
            if checkpoint is not None:
                _write_checkpoint(checkpoint, members, scanned=position, total=len(urls))
        if position % 100 == 0:
            fetcher.log.event("enumeration_progress", scanned=position, total=len(urls),
                              members=len(members))

    fetcher.log.event("person_enumeration_finished", scanned=len(urls), members=len(members))
    return members


def _write_checkpoint(path: Path, members: list[PersonProfile], scanned: int, total: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "scanned": scanned,
                "total_candidates": total,
                "members": [
                    {
                        "url": m.url,
                        "name": m.name,
                        "slug": m.slug,
                        "organisation_slugs": list(m.organisation_slugs),
                        "organisation_names": list(m.organisation_names),
                        "publication_urls": list(m.publication_urls),
                    }
                    for m in members
                ],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def load_members(path: Path) -> list[PersonProfile]:
    """Reload a checkpoint, so the publication pass can run without re-scanning."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        PersonProfile(
            url=row["url"],
            name=row["name"],
            organisation_slugs=tuple(row["organisation_slugs"]),
            organisation_names=tuple(row["organisation_names"]),
            publication_urls=tuple(row["publication_urls"]),
        )
        for row in data["members"]
    ]


def publication_urls_for(members: list[PersonProfile]) -> list[str]:
    """Union of the outputs linked from every member's profile, order preserved."""
    urls: list[str] = []
    for member in members:
        urls.extend(member.publication_urls)
    return list(dict.fromkeys(urls))


def member_slugs(members: list[PersonProfile]) -> set[str]:
    return {member.slug for member in members}
