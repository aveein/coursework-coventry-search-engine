"""Demonstrate query analysis, phrase matching and ranking on the real index."""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from indexer.inverted_index import FIELD_NAMES
from search.phrase import phrase_matches
from search.processor import load_processor
from search.query import parse_query


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["split", "phrase", "rank"], default="rank")
    parser.add_argument("--query", default="mental health")
    parser.add_argument("--phrase", default='"mental health"')
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    processor = load_processor(config)
    analyzer = processor.analyzer

    if args.mode == "split":
        for raw in [args.query, args.phrase, f'{args.phrase} nursing intervention', "The Nurses' Studies"]:
            parsed = parse_query(raw, analyzer)
            print(f"query   : {raw}")
            print(f"  terms : {parsed.terms}")
            print(f"  phrase: {parsed.phrases}")
            print(f"  scored: {parsed.all_terms}")
            print()
        print("Documents were analysed by this same callable at index time,")
        print("so a query term cannot fail to match an identical document term.")
        return 0

    if args.mode == "phrase":
        parsed = parse_query(args.phrase, analyzer)
        if not parsed.phrases:
            print(f"{args.phrase} did not yield a multi-term phrase")
            return 0
        phrase = parsed.phrases[0]
        print(f"phrase: {args.phrase}  ->  analysed {phrase}\n")

        both = processor.index.documents_containing(phrase[0])
        for term in phrase[1:]:
            both &= processor.index.documents_containing(term)
        adjacent = {
            d for d in both
            if any(phrase_matches(processor.index, phrase, d, f) for f in FIELD_NAMES)
        }
        rejected = both - adjacent
        print(f"documents containing every term anywhere : {len(both)}")
        print(f"documents where the terms are adjacent   : {len(adjacent)}")
        print(f"REJECTED (terms present but not adjacent): {len(rejected)}\n")
        for doc_id in list(rejected)[:3]:
            print(f"  rejected: {processor.index.documents[doc_id].get('title','')[:70]}")
        for doc_id in list(adjacent)[:3]:
            print(f"  matched : {processor.index.documents[doc_id].get('title','')[:70]}")
        print("\nWithout positional postings the rejected documents would have matched.")
        return 0

    for ranker in ("tfidf", "bm25"):
        response = processor.search(args.query, ranker=ranker, limit=5)
        print(f"=== {ranker}  '{response.query}'  "
              f"{response.total} results in {response.elapsed_ms:.1f} ms ===")
        for position, result in enumerate(response.results, start=1):
            authors = ", ".join(a.get("name", "") for a in result.authors[:3])
            linked = sum(1 for a in result.authors if a.get("profile_url"))
            print(f" {position}. [{result.score:>7.4f}] {result.title[:64]}")
            print(f"    {authors[:60]}  ({result.year})  profiles linked: {linked}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
