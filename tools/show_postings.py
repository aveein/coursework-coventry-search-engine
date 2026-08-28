"""Print the postings list for a real term, as evidence of the index structure."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from indexer.inverted_index import FIELD_NAMES, InvertedIndex
from indexer.preprocess import analyzer_from_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--term", default="health")
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    analyzer = analyzer_from_config(config)
    index = InvertedIndex.load(Path(config["paths"]["models"]) / "index.json", analyzer)

    stats = index.statistics()
    print(f"index: {stats['documents']} documents, {stats['vocabulary']} terms, "
          f"{stats['postings']} postings, {stats['positions']} positions")

    analysed = analyzer(args.term)
    if not analysed:
        print(f"'{args.term}' analyses to nothing (stopword?)")
        return 0
    term = analysed[0]
    print(f"\nquery term '{args.term}'  ->  analysed form '{term}'\n")

    for field_name in FIELD_NAMES:
        entry = index.postings_for(term, field_name)
        if entry is None:
            print(f"{field_name:<9} df=0")
            continue
        print(f"{field_name:<9} df={entry.document_frequency}")
        for posting in list(entry)[:4]:
            title = index.documents.get(posting.doc_id, {}).get("title", "")[:52]
            print(f"    {posting.doc_id[:34]:<34} tf={posting.term_frequency:<3} "
                  f"pos={posting.positions[:8]}")
            print(f"        {title}")
        if len(entry) > 4:
            print(f"    ... {len(entry) - 4} more documents")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
