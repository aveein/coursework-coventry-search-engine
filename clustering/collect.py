"""CLI: build the Task 2 corpus and its provenance record.

    python -m clustering.collect --source wikinews
    python -m clustering.collect --source bbc        # demonstrates the refusal
    python -m clustering.collect --source manual --file data/corpus/manual.csv
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import yaml

from crawler.fetcher import CrawlLog, Fetcher
from crawler.robots import RobotsUnavailable
from indexer.preprocess import analyzer_from_config

from .corpus import Corpus
from .sources import BBCRssCollector, ManualCollector, SourceRefused, WikinewsCollector

BBC_FEEDS = {
    "economics": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "entertainment": "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml",
    "politics": "https://feeds.bbci.co.uk/news/politics/rss.xml",
}


def load_config(path: str = "config.yaml") -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Collect the Task 2 clustering corpus.")
    parser.add_argument("--source", choices=["wikinews", "bbc", "manual"], default="wikinews")
    parser.add_argument("--file", type=Path, help="input file for --source manual")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--out", type=Path, help="corpus directory (default from config)")
    parser.add_argument(
        "--max-per-category",
        type=int,
        help="override config; useful for a fast smoke run",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    config = load_config(args.config)

    collection = config["collection"]
    out_dir = args.out or Path(config["paths"]["corpus"])
    log = CrawlLog(
        path=Path(config["paths"]["logs"]) / "collect.jsonl",
        run_id=f"collect-{int(time.time())}",
    )
    fetcher = Fetcher(
        user_agent=config["project"]["user_agent"],
        log=log,
        default_delay=collection["default_delay_seconds"],
        jitter=collection["jitter_seconds"],
        timeout=collection["timeout_seconds"],
        max_retries=collection["max_retries"],
        backoff_factor=collection["backoff_factor"],
        cache_path=Path(config["paths"]["data"]) / "http_cache_collect.json",
    )
    analyzer = analyzer_from_config(config)
    corpus = Corpus()

    try:
        if args.source == "wikinews":
            settings = collection["wikinews"]
            collector = WikinewsCollector(
                fetcher=fetcher,
                base_url=settings["base_url"],
                categories=settings["categories"],
                licence=settings["licence"],
                licence_url=settings["licence_url"],
                max_per_category=args.max_per_category or collection["max_documents_per_category"],
                candidate_multiplier=collection["candidate_multiplier"],
                min_tokens=collection["min_document_tokens"],
                analyzer=analyzer,
                subcategory_pages=settings.get("subcategory_pages", 0),
                random_seed=config["project"]["random_state"],
            )
            corpus = collector.collect(corpus)
        elif args.source == "bbc":
            collector = BBCRssCollector(fetcher=fetcher, feeds=BBC_FEEDS)
            corpus = collector.collect(corpus)
        else:
            if not args.file:
                print("--source manual requires --file", file=sys.stderr)
                return 2
            corpus = ManualCollector(path=args.file).collect(corpus)
    except SourceRefused as refusal:
        # Not an error condition: this is the politeness layer doing its job, and
        # the message is quotable evidence for the report's ethics section.
        print(f"\nSOURCE REFUSED -- {refusal}\n", file=sys.stderr)
        summary = log.write()
        fetcher.save_cache()
        print(json.dumps(summary, indent=2))
        return 3
    except RobotsUnavailable as error:
        print(f"\nABORTED -- {error}\n", file=sys.stderr)
        return 4

    corpus.save(out_dir)
    fetcher.save_cache()
    summary = log.write()

    description = corpus.describe()
    Path(config["paths"]["results"]).mkdir(parents=True, exist_ok=True)
    (Path(config["paths"]["results"]) / "corpus_summary.json").write_text(
        json.dumps({"corpus": description, "run": summary}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\n=== corpus ===")
    print(json.dumps(description, indent=2, ensure_ascii=False))
    print("\n=== crawl run ===")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
