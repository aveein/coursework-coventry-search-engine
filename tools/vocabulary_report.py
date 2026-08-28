"""Measure what each normalisation strategy does to the vocabulary.

This is the evidence behind the preprocessing section: the stemming-versus-
lemmatisation argument is a claim about vocabulary compression, so it is
measured on the project's own corpora rather than asserted.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from indexer.preprocess import analyzer_from_config, vocabulary_of


def load_texts() -> dict[str, list[str]]:
    corpora: dict[str, list[str]] = {}
    publications = Path("data/corpus/publications.json")
    if publications.exists():
        records = json.loads(publications.read_text(encoding="utf-8"))
        corpora["PurePortal publications"] = [
            f"{r.get('title','')} {r.get('abstract','')}" for r in records
        ]
    documents = Path("data/corpus/documents.jsonl")
    if documents.exists():
        corpora["Wikinews clustering corpus"] = [
            json.loads(line)["text"] for line in documents.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    return corpora


def main() -> int:
    config = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    corpora = load_texts()
    if not corpora:
        print("no corpus available yet")
        return 1

    for name, texts in corpora.items():
        print(f"=== {name} ({len(texts)} documents) ===")
        sizes: dict[str, int] = {}
        for normaliser in ("none", "porter", "wordnet"):
            try:
                analyzer = analyzer_from_config(config, normaliser_override=normaliser)
                sizes[normaliser] = len(vocabulary_of(analyzer, texts))
            except LookupError:
                print(f"  {normaliser:<9} unavailable (NLTK wordnet not downloaded)")
        baseline = sizes.get("none")
        for normaliser, size in sizes.items():
            if baseline and normaliser != "none":
                delta = 100.0 * (baseline - size) / baseline
                print(f"  {normaliser:<9} {size:>6} terms   ({delta:5.1f}% smaller than unstemmed)")
            else:
                print(f"  {normaliser:<9} {size:>6} terms   (baseline)")
        print()

    analyzer = analyzer_from_config(config)
    sample = "Nurses are nursing patients; the studies studied community health outcomes."
    print("worked example, default pipeline")
    print(f"  input : {sample}")
    print(f"  output: {analyzer(sample)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
