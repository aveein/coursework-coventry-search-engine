"""Weekly scheduled recrawl.

    python3 -m crawler.scheduler --now      # run once, immediately
    python3 -m crawler.scheduler            # start the weekly schedule

The scheduled job and the manual "run now" path call the same function. That is
the whole design: a scheduler that invokes a separate copy of the pipeline will
drift from the one that gets tested, and the failure only shows up a week later
in a log nobody is reading.
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import yaml
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from crawler import crawl
from indexer import build_index

logger = logging.getLogger(__name__)


def run_pipeline(config_path: str = "config.yaml") -> dict:
    """Crawl, then update the index. The single code path both entry points use."""
    started = time.perf_counter()
    logger.info("scheduled run starting")
    crawl_status = crawl.main(["--config", config_path])
    index_status = build_index.main(["--config", config_path]) if crawl_status == 0 else None
    summary = {
        "crawl_exit": crawl_status,
        "index_exit": index_status,
        "seconds": round(time.perf_counter() - started, 1),
    }
    logger.info("scheduled run finished: %s", summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Schedule the weekly recrawl.")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--now", action="store_true", help="run once and exit")
    parser.add_argument("--background", action="store_true",
                        help="return immediately (used when embedded in the web app)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    settings = config["schedule"]

    if args.now:
        run_pipeline(args.config)
        return 0

    trigger = CronTrigger(
        day_of_week=settings["day_of_week"],
        hour=settings["hour"],
        minute=settings["minute"],
        timezone=settings.get("timezone", "UTC"),
    )
    scheduler = BackgroundScheduler() if args.background else BlockingScheduler()
    scheduler.add_job(
        run_pipeline,
        trigger=trigger,
        args=[args.config],
        id="weekly_recrawl",
        # A run that overruns must not have a second copy started on top of it:
        # two crawlers against one host would double the request rate and break
        # the crawl-delay guarantee.
        max_instances=1,
        coalesce=True,
        misfire_grace_time=settings.get("misfire_grace_seconds", 3600),
    )
    logger.info("weekly recrawl scheduled: %s", trigger)
    scheduler.start()
    if args.background:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
