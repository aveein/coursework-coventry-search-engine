"""Summarise the crawled corpus, including the two different notions of recall.

The brief's qualifying rule and PurePortal's own organisation count measure
different things, and conflating them would misreport the crawl:

* the brief asks for publications where *at least one co-author is a member* of
  the centre, which is a property of the authors;
* the organisation page's headline count is the number of outputs *tagged to the
  organisation* in Pure, which is a property of the record.

A publication by a centre member that Pure attributes to their other affiliation
satisfies the first and not the second. Both are therefore reported, along with
the ceiling imposed by profile pages listing only a handful of outputs each.
"""

from __future__ import annotations

import collections
import json
from pathlib import Path

import yaml


def main() -> int:
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    site = config["site"]
    records = json.loads(Path("data/corpus/publications.json").read_text(encoding="utf-8"))
    members = json.loads(Path("data/corpus/members.json").read_text(encoding="utf-8"))["members"]

    print(f"members discovered        : {len(members)} "
          f"(site advertises {site['expected_profiles']})")

    linked = [len(m["publication_urls"]) for m in members]
    capped = sum(1 for c in linked if c >= 5)
    print(f"  profiles listing 0 outputs: {sum(1 for c in linked if c == 0)}")
    print(f"  profiles at the 5-output ceiling: {capped} "
          f"({100 * capped / len(members):.0f}% -- their remaining outputs are unreachable,")
    print(f"    because 'View all' points at a listing route that returns HTTP 403)")

    print(f"\npublications indexed      : {len(records)}")
    tagged = [r for r in records
              if any(site["organisation_name"] in o for o in r.get("organisations", []))]
    print(f"  tagged to the centre in Pure : {len(tagged)} "
          f"(site advertises {site['expected_outputs']} research outputs)")
    print(f"  qualified by co-authorship only: {len(records) - len(tagged)}")
    print(f"  => recall against the advertised org count: "
          f"{100 * len(tagged) / site['expected_outputs']:.0f}%")

    years = collections.Counter(r["year"] for r in records if r.get("year"))
    print(f"\nyears                     : {min(years) if years else '-'}"
          f"-{max(years) if years else '-'}  "
          f"({sum(1 for r in records if not r.get('year'))} with no year)")
    recent = sorted(years.items())[-6:]
    print("  " + "  ".join(f"{y}:{n}" for y, n in recent))

    with_abstract = sum(1 for r in records if r.get("abstract"))
    authors = [len(r["authors"]) for r in records]
    internal = sum(1 for r in records for a in r["authors"] if a.get("profile_url"))
    print(f"\nwith abstract             : {with_abstract} "
          f"({100 * with_abstract / max(len(records), 1):.0f}%)")
    print(f"mean authors per paper    : {sum(authors) / max(len(authors), 1):.1f}")
    print(f"linked author profiles    : {internal}")

    types = collections.Counter(r.get("publication_type", "?").split("›")[0].strip()
                                for r in records)
    print("\npublication types:")
    for name, count in types.most_common(5):
        print(f"  {count:4d}  {name[:56]}")

    # Written out so the report reads these rather than having them retyped.
    Path("data/results").mkdir(parents=True, exist_ok=True)
    Path("data/results/corpus_recall.json").write_text(json.dumps({
        "members_found": len(members),
        "members_advertised": site["expected_profiles"],
        "profiles_with_no_outputs": sum(1 for c in linked if c == 0),
        "profiles_at_ceiling": capped,
        "profiles_at_ceiling_pct": round(100 * capped / len(members), 1),
        "publications_indexed": len(records),
        "org_tagged": len(tagged),
        "org_tagged_advertised": site["expected_outputs"],
        "org_recall_pct": round(100 * len(tagged) / site["expected_outputs"], 1),
        "coauthor_only": len(records) - len(tagged),
        "with_abstract": with_abstract,
        "mean_authors": round(sum(authors) / max(len(authors), 1), 2),
        "linked_author_profiles": internal,
    }, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
