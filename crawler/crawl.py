"""CLI: crawl the centre's publications into a JSON corpus.

    python3 -m crawler.crawl --limit 40        # smoke run over the first N profiles
    python3 -m crawler.crawl                   # full run (slow: crawl-delay 5s)
    python3 -m crawler.crawl --members-only    # stop after building the member set
    python3 -m crawler.crawl --from-checkpoint # skip discovery, reuse members.json

A publication qualifies only if at least one of its authors has a PurePortal
profile in the member set. Membership is tested on profile URLs, never on author
name strings: "J. Smith" and "John Smith" would both over- and under-match, and
the slug in the profile URL is Pure's own identifier.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import yaml

from .discover import discover_members, load_members, member_slugs, publication_urls_for
from .fetcher import CrawlLog, Fetcher
from .models import Publication
from .parse_publication import parse_publication
from .robots import RobotsUnavailable


def load_config(path: str = "config.yaml") -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Crawl the centre's publications.")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--limit", type=int, help="only scan the first N profiles")
    parser.add_argument("--members-only", action="store_true")
    parser.add_argument("--from-checkpoint", action="store_true",
                        help="reuse data/corpus/members.json instead of re-scanning")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    config = load_config(args.config)

    site = config["site"]
    corpus_dir = Path(config["paths"]["corpus"])
    members_path = corpus_dir / "members.json"
    publications_path = corpus_dir / "publications.json"

    log = CrawlLog(path=Path(config["paths"]["logs"]) / "crawl.jsonl",
                   run_id=f"crawl-{int(time.time())}")
    fetcher = Fetcher(
        user_agent=config["project"]["user_agent"],
        log=log,
        default_delay=config["collection"]["default_delay_seconds"],
        jitter=config["collection"]["jitter_seconds"],
        timeout=config["collection"]["timeout_seconds"],
        max_retries=config["collection"]["max_retries"],
        backoff_factor=config["collection"]["backoff_factor"],
        cache_path=Path(config["paths"]["data"]) / "http_cache_pureportal.json",
    )

    try:
        policy = fetcher.policy_for(site["base_url"])
        print(f"crawl-delay in use: {policy.crawl_delay(config['collection']['default_delay_seconds'])}s "
              f"({policy.crawl_delay_source(config['collection']['default_delay_seconds'])})")

        if args.from_checkpoint and members_path.exists():
            members = load_members(members_path)
            log.event("members_loaded_from_checkpoint", count=len(members))
        else:
            members = discover_members(
                fetcher,
                base_url=site["base_url"],
                organisation_slug=site["organisation_slug"],
                checkpoint=members_path,
                limit=args.limit,
            )
    except RobotsUnavailable as error:
        print(f"\nABORTED -- {error}\n", file=sys.stderr)
        return 4

    print(f"\nmembers found: {len(members)}")
    if args.members_only:
        fetcher.save_cache()
        print(json.dumps(log.write(), indent=2))
        return 0

    candidates = publication_urls_for(members)
    slugs = member_slugs(members)
    log.event("publication_candidates", count=len(candidates))
    print(f"candidate publications: {len(candidates)}")

    publications: list[Publication] = []
    rejected = 0
    for url in candidates:
        result = fetcher.get(url, base_url=site["base_url"])
        if not result.ok or result.text is None:
            continue
        publication = parse_publication(result.text, url)
        if publication is None:
            continue
        # The qualifying condition from the brief, applied per document rather
        # than assumed from where the URL was found.
        if not any(author.slug in slugs for author in publication.authors):
            rejected += 1
            log.event("rejected_no_member_author", url=url, title=publication.title[:80])
            continue
        publications.append(publication)

    corpus_dir.mkdir(parents=True, exist_ok=True)
    publications_path.write_text(
        json.dumps([p.to_dict() for p in publications], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    fetcher.save_cache()

    log.count("publications_indexed", len(publications))
    log.count("publications_rejected", rejected)
    summary = log.write()

    with_year = sum(1 for p in publications if p.year)
    with_abstract = sum(1 for p in publications if p.abstract)
    internal = sum(1 for p in publications for a in p.authors if a.is_internal)
    stats = {
        "members": len(members),
        "candidate_publications": len(candidates),
        "publications_indexed": len(publications),
        "publications_rejected": rejected,
        "with_year": with_year,
        "with_abstract": with_abstract,
        "mean_authors": round(sum(len(p.authors) for p in publications) / max(len(publications), 1), 2),
        "linked_author_profiles": internal,
    }
    Path(config["paths"]["results"]).mkdir(parents=True, exist_ok=True)
    (Path(config["paths"]["results"]) / "crawl_summary.json").write_text(
        json.dumps({"corpus": stats, "run": summary}, indent=2), encoding="utf-8")

    print("\n=== corpus ===")
    print(json.dumps(stats, indent=2))
    print("\n=== crawl run ===")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
