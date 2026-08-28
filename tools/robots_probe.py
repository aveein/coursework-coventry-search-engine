"""Show the access policy this crawler derives from a host's robots.txt.

Written as a module rather than an inline snippet so the figure it produces
shows a readable command instead of a wall of semicolons.
"""

from __future__ import annotations

import argparse
import urllib.request
import urllib.robotparser
from pathlib import Path

import yaml

from crawler.robots import AccessPolicy

PROBES = [
    ("/en/organisations/centre-for-healthcare-and-community-transformation/", "organisation page"),
    ("/en/publications/some-paper/", "publication detail page"),
    ("/en/organisations/x/publications/?format=rss", "RSS export route"),
    ("/en/organisations/x/publications/?export=xls", "XLS export route"),
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="https://pureportal.coventry.ac.uk")
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    agent = config["project"]["user_agent"]

    request = urllib.request.Request(f"{args.host}/robots.txt", headers={"User-Agent": agent})
    text = urllib.request.urlopen(request, timeout=30).read().decode("utf-8")
    policy = AccessPolicy.from_robots_text(args.host, text, agent)

    print(f"host              : {policy.host}")
    print(f"Crawl-delay in use: {policy.crawl_delay(1.0)} s")
    print(f"  source          : {policy.crawl_delay_source(1.0)}")
    print(f"prose prohibitions: {len(policy.prose_prohibitions)}")
    print(f"wildcard rules    : {[r.pattern for r in policy.path_rules]}\n")

    for path, label in PROBES:
        decision = policy.may_fetch(args.host + path)
        verdict = "ALLOWED" if decision.allowed else "BLOCKED"
        print(f"{label:<26} {verdict}")
        if not decision.allowed:
            print(f"{'':<26}   {decision.reason}")

    # The gap this layer exists to close.
    stock = urllib.robotparser.RobotFileParser()
    stock.parse(text.splitlines())
    rss = args.host + "/en/organisations/x/publications/?format=rss"
    print(f"\nurllib.robotparser verdict on the RSS route: "
          f"{'ALLOWED' if stock.can_fetch(agent, rss) else 'BLOCKED'}")
    print("  (stock RobotFileParser has no wildcard support: RuleLine.applies_to")
    print("   is a prefix comparison, so '/*?*format=rss' matches nothing.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
