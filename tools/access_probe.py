"""Probe each class of PurePortal route and record what it returns.

This exists because the report makes a strong claim -- that the organisation's
listing routes are unreachable -- while also reporting a full corpus. Both are
true, and the probe is the evidence that reconciles them: the blocked routes were
never needed, because enumeration was rebuilt from routes that answer normally.

Every request honours the Crawl-delay parsed from robots.txt.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import requests
import yaml

from crawler.robots import AccessPolicy

ROUTES = [
    ("robots.txt", "/robots.txt", "policy"),
    ("sitemap index", "/sitemap.xml", "enumeration"),
    ("sitemap persons shard", "/sitemap/persons.xml", "enumeration"),
    ("organisation landing page", "/en/organisations/centre-for-healthcare-and-community-transformation/", "detail"),
    ("organisation network page", "/en/organisations/centre-for-healthcare-and-community-transformation/network/", "detail"),
    ("person detail page", "/en/persons/david-mcwilliams/", "detail"),
    ("publication detail page", "/en/publications/management-led-interventions-for-workplace-stress-and-mental-heal/", "detail"),
    ("organisation PERSONS listing", "/en/organisations/centre-for-healthcare-and-community-transformation/persons/", "listing"),
    ("organisation PUBLICATIONS listing", "/en/organisations/centre-for-healthcare-and-community-transformation/publications/", "listing"),
    ("organisation publications, page 2", "/en/organisations/centre-for-healthcare-and-community-transformation/publications/?page=1", "listing"),
    ("person publications listing", "/en/persons/david-mcwilliams/publications/", "listing"),
    ("site-wide publications listing", "/en/publications/", "listing"),
]


def main() -> int:
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    base = config["site"]["base_url"]
    agent = config["project"]["user_agent"]

    session = requests.Session()
    session.headers["User-Agent"] = agent

    robots = session.get(f"{base}/robots.txt", timeout=30)
    policy = AccessPolicy.from_robots_text(base, robots.text, agent)
    delay = policy.crawl_delay(config["collection"]["default_delay_seconds"])
    print(f"User-Agent : {agent}")
    print(f"Crawl-delay: {delay}s ({policy.crawl_delay_source(1.0)})\n")

    rows = []
    print(f"{'route class':<12}{'route':<38}{'status':>7}  {'cf-mitigated':<12} bytes")
    for label, path, kind in ROUTES:
        time.sleep(delay)
        response = session.get(base + path, timeout=30, allow_redirects=False)
        mitigated = response.headers.get("cf-mitigated", "")
        rows.append({
            "label": label, "path": path, "class": kind,
            "status": response.status_code,
            "cf_mitigated": mitigated,
            "bytes": len(response.content),
            "transport": "requests (plain HTTP)",
        })
        print(f"{kind:<12}{label:<38}{response.status_code:>7}  {mitigated or '-':<12} {len(response.content)}")

    Path("data/results").mkdir(parents=True, exist_ok=True)
    Path("data/results/access_probe.json").write_text(json.dumps({
        "user_agent": agent, "crawl_delay": delay,
        "crawl_delay_source": policy.crawl_delay_source(1.0),
        "transport": "requests.Session over plain HTTP; no browser or rendering engine",
        "routes": rows,
    }, indent=2), encoding="utf-8")

    ok = [r for r in rows if r["status"] == 200]
    blocked = [r for r in rows if r["status"] == 403]
    print(f"\n200: {len(ok)}   403: {len(blocked)}")
    print(f"all 403s are class 'listing': {all(r['class'] == 'listing' for r in blocked)}")
    print(f"all listings are 403        : {all(r['status'] == 403 for r in rows if r['class'] == 'listing')}")
    print("\nwritten: data/results/access_probe.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
