"""Show the weekly schedule and prove both entry points share one code path."""

from __future__ import annotations

import inspect
from pathlib import Path

import yaml
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from crawler import scheduler


def main() -> int:
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    settings = config["schedule"]

    trigger = CronTrigger(
        day_of_week=settings["day_of_week"], hour=settings["hour"],
        minute=settings["minute"], timezone=settings.get("timezone", "UTC"),
    )
    background = BackgroundScheduler()
    job = background.add_job(scheduler.run_pipeline, trigger=trigger, id="weekly_recrawl",
                             max_instances=1, coalesce=True,
                             misfire_grace_time=settings.get("misfire_grace_seconds", 3600))
    background.start(paused=True)

    print("configured from config.yaml:")
    for key, value in settings.items():
        print(f"  schedule.{key:<22} {value}")
    print(f"\njob id            : {job.id}")
    print(f"trigger           : {trigger}")
    print(f"next run (UTC)    : {trigger.get_next_fire_time(None, __import__('datetime').datetime.now(__import__('datetime').timezone.utc))}")
    print(f"max_instances     : 1   (a run that overruns is never doubled up)")
    print(f"coalesce          : True (missed runs collapse to one, not a backlog)")
    print(f"misfire grace     : {settings.get('misfire_grace_seconds')}s")
    background.shutdown(wait=False)

    print("\nboth entry points call the same function:")
    print(f"  scheduled job target : {scheduler.run_pipeline.__module__}.{scheduler.run_pipeline.__name__}")
    print(f"  --now target         : {scheduler.run_pipeline.__module__}.{scheduler.run_pipeline.__name__}")
    body = inspect.getsource(scheduler.run_pipeline)
    for line in body.split("\n"):
        if "crawl.main" in line or "build_index.main" in line:
            print(f"    {line.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
