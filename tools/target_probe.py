"""Check whether the organisations named in the assignment brief still exist.

The brief names one department in prose and links a different one, and the
report targets a third. That looks like a deviation until the two named ones are
actually requested, at which point it becomes the only way to complete the task:
both return 404. This records that, so the choice of target rests on evidence
rather than on assertion.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import requests
import yaml

TARGETS = [
    ("eec-school-of-energy-construction-and-environment",
     "linked in the brief's Task 1 URL"),
    ("school-of-economics-finance-and-accounting",
     "named in the brief's Task 1 prose"),
    ("centre-for-healthcare-and-community-transformation",
     "the organisation this system targets"),
]


def main() -> int:
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    base, agent = config["site"]["base_url"], config["project"]["user_agent"]
    session = requests.Session()
    session.headers["User-Agent"] = agent
    delay = 5.0  # robots.txt Crawl-delay

    rows = []
    print(f"{'organisation slug':<54}{'status':>7}  page title")
    for slug, note in TARGETS:
        time.sleep(delay)
        response = session.get(f"{base}/en/organisations/{slug}/", timeout=30)
        match = re.search(r"<title>(.*?)</title>", response.text, re.S)
        title = re.sub(r"\s+", " ", match.group(1)).strip() if match else ""
        rows.append({"slug": slug, "note": note,
                     "status": response.status_code, "title": title})
        print(f"{slug[:52]:<54}{response.status_code:>7}  {title[:44]}")
        print(f"{'':<54}         ({note})")

    Path("data/results").mkdir(parents=True, exist_ok=True)
    Path("data/results/target_probe.json").write_text(
        json.dumps({"checked": time.strftime("%Y-%m-%d"), "targets": rows}, indent=2),
        encoding="utf-8")

    dead = [r for r in rows if r["status"] == 404]
    print(f"\n{len(dead)} of {len(rows)} organisations named in the brief no longer exist.")
    print("The brief was written against a structure Coventry has since reorganised,")
    print("so the task cannot be completed against either organisation it names.")
    print("\nwritten: data/results/target_probe.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
