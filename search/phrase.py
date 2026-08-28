"""Phrase matching over positional postings.

A phrase query is the reason the index stores positions at all. Without them the
best available answer is a conjunction, which matches any document containing
every term anywhere -- so "machine learning" would match a document about
learning outcomes in machine shops. The check below is the positional
intersection that makes the difference: it requires the terms to occupy
consecutive positions in the analysed stream, and rejects a document where both
terms are present but apart.
"""

from __future__ import annotations

from indexer.inverted_index import FIELD_NAMES, InvertedIndex

__all__ = ["phrase_matches", "documents_matching_phrase"]


def _positions(index: InvertedIndex, term: str, field_name: str, doc_id: str) -> list[int]:
    entry = index.postings_for(term, field_name)
    if entry is None:
        return []
    posting = entry.postings.get(doc_id)
    return posting.positions if posting else []


def phrase_matches(index: InvertedIndex, phrase: list[str], doc_id: str,
                   field_name: str) -> bool:
    """True if the terms appear consecutively in this document's field.

    Implemented as a running intersection: start from the positions of the first
    term, then keep only those that are followed by the next term at the next
    position. Each step can only shrink the candidate set, so the cost is bounded
    by the rarest term's occurrences rather than by document length.
    """
    if not phrase:
        return False
    candidates = set(_positions(index, phrase[0], field_name, doc_id))
    if not candidates:
        return False
    for offset, term in enumerate(phrase[1:], start=1):
        following = set(_positions(index, term, field_name, doc_id))
        if not following:
            return False
        candidates = {p for p in candidates if p + offset in following}
        if not candidates:
            return False
    return True


def documents_matching_phrase(index: InvertedIndex, phrase: list[str]) -> set[str]:
    """Documents where the phrase occurs adjacently in at least one field.

    Candidates are drawn from the rarest term's postings rather than from the
    whole collection: a document that lacks any one phrase term cannot contain
    the phrase, so intersecting first is both correct and much cheaper.
    """
    if not phrase:
        return set()

    candidates: set[str] | None = None
    for term in phrase:
        containing = index.documents_containing(term)
        candidates = containing if candidates is None else candidates & containing
        if not candidates:
            return set()

    return {
        doc_id
        for doc_id in (candidates or set())
        if any(phrase_matches(index, phrase, doc_id, name) for name in FIELD_NAMES)
    }
