"""Records produced by the PurePortal parsers.

Frozen dataclasses rather than dictionaries: a typo in a dictionary key is a
silent None at the point of use, whereas a typo in an attribute name fails where
it is written. The corpus is small enough that the cost is irrelevant and the
records are serialised to JSON at the boundary anyway.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

__all__ = ["Author", "Publication", "PersonProfile"]


@dataclass(frozen=True)
class Author:
    """One author of a publication.

    ``profile_url`` is None for authors with no PurePortal profile -- typically
    external collaborators. That distinction is what the centre-membership test
    runs on, so it is preserved rather than flattened into a name string.
    """

    name: str
    profile_url: str | None = None

    @property
    def slug(self) -> str | None:
        if not self.profile_url:
            return None
        return self.profile_url.rstrip("/").rsplit("/", 1)[-1]

    @property
    def is_internal(self) -> bool:
        return self.profile_url is not None


@dataclass(frozen=True)
class Publication:
    """A research output, as the index will see it."""

    url: str
    title: str
    authors: tuple[Author, ...]
    year: int | None
    abstract: str = ""
    publication_type: str = ""
    organisations: tuple[str, ...] = ()
    doi: str = ""
    last_modified: str = ""

    @property
    def doc_id(self) -> str:
        """Pure's own slug: stable across title edits, unlike the title itself."""
        return self.url.rstrip("/").rsplit("/", 1)[-1]

    def to_dict(self) -> dict:
        record = asdict(self)
        record["doc_id"] = self.doc_id
        return record

    @classmethod
    def from_dict(cls, record: dict) -> "Publication":
        data = {k: v for k, v in record.items() if k != "doc_id"}
        data["authors"] = tuple(Author(**a) for a in data.get("authors", ()))
        data["organisations"] = tuple(data.get("organisations", ()))
        return cls(**data)


@dataclass(frozen=True)
class PersonProfile:
    """A PurePortal profile, used to decide centre membership."""

    url: str
    name: str
    organisation_slugs: tuple[str, ...] = ()
    organisation_names: tuple[str, ...] = ()
    publication_urls: tuple[str, ...] = ()

    @property
    def slug(self) -> str:
        return self.url.rstrip("/").rsplit("/", 1)[-1]

    def belongs_to(self, organisation_slug: str) -> bool:
        return organisation_slug in self.organisation_slugs
