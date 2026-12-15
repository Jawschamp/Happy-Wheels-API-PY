"""Structured response models for Happy Wheels API data."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterator, Sequence

from .constants import CHARACTERS


def _as_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_date(value: Any) -> date | None:
    text = _as_optional_str(value)
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def character_name(index: int) -> str:
    """Return the character label for a level `@pc` index."""
    if 0 <= index < len(CHARACTERS):
        return CHARACTERS[index]
    return f"Unknown({index})"


@dataclass(frozen=True, slots=True)
class User:
    """A Happy Wheels user reference (id and/or username)."""

    id: int | None = None
    username: str | None = None

    @property
    def profile_url(self) -> str | None:
        if self.id is None:
            return None
        return f"https://totaljerkface.com/profile.tjf?uid={self.id}"

    def __str__(self) -> str:
        if self.username and self.id is not None:
            return f"{self.username} ({self.id})"
        if self.username:
            return self.username
        if self.id is not None:
            return str(self.id)
        return "Unknown user"


@dataclass(frozen=True, slots=True)
class UserProfile:
    """Profile fields scraped from `profile.tjf` HTML (verified live)."""

    id: int
    username: str
    active: bool = True
    date_joined: date | None = None
    website: str | None = None
    location: str | None = None
    gender: str | None = None
    raw: dict[str, str] = field(default_factory=dict, repr=False)

    @property
    def user(self) -> User:
        return User(id=self.id, username=self.username)


@dataclass(frozen=True, slots=True)
class Level:
    """A published Happy Wheels level metadata record."""

    id: int
    name: str
    author: User
    description: str | None = None
    published_at: date | None = None
    character_id: int = 0
    play_count: int = 0
    votes: int = 0
    rating: float = 0.0
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def character(self) -> str:
        return character_name(self.character_id)

    @property
    def url(self) -> str:
        return f"https://totaljerkface.com/happy_wheels.tjf?level_id={self.id}"

    @classmethod
    def from_xml_dict(cls, data: dict[str, Any]) -> Level:
        """Build a Level from one xmltodict `<lv>` mapping."""
        level_id = _as_int(data.get("@id") or data.get("id"))
        name = _as_optional_str(data.get("@ln") or data.get("ln")) or ""
        author = User(
            id=_as_int(data.get("@ui") or data.get("ui")) or None,
            username=_as_optional_str(data.get("@un") or data.get("un")),
        )
        description = data.get("uc")
        if isinstance(description, dict):
            # xmltodict may nest text; keep string form when possible
            description = description.get("#text")
        return cls(
            id=level_id,
            name=name,
            author=author,
            description=_as_optional_str(description),
            published_at=_parse_date(data.get("@dp") or data.get("dp")),
            character_id=_as_int(data.get("@pc") or data.get("pc")),
            play_count=_as_int(data.get("@ps") or data.get("ps")),
            votes=_as_int(data.get("@vs") or data.get("vs")),
            rating=_as_float(data.get("@rg") or data.get("rg")),
            raw=dict(data),
        )


@dataclass(frozen=True, slots=True)
class LevelPage:
    """A page of levels plus pagination metadata from `<lvs>`.

    Attributes:
        levels: Levels on this page.
        page: Page number from `@pg` when present.
        page_size: Page size from `@pp` when present (observed 500).
        raw: Original parsed `<lvs>` mapping.
    """

    levels: tuple[Level, ...]
    page: int = 1
    page_size: int = 500
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    def __iter__(self) -> Iterator[Level]:
        return iter(self.levels)

    def __len__(self) -> int:
        return len(self.levels)

    def __getitem__(self, index: int) -> Level:
        return self.levels[index]

    @property
    def is_empty(self) -> bool:
        return not self.levels


def coerce_level_nodes(value: Any) -> list[dict[str, Any]]:
    """Normalize xmltodict `lv` value (dict, list, or missing) to a list of dicts."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        return [value]
    return []


def parse_level_page(parsed: dict[str, Any]) -> LevelPage:
    """Parse a full xmltodict document containing `<lvs>` into a LevelPage."""
    lvs = parsed.get("lvs")
    if lvs is None or lvs == "":
        return LevelPage(levels=(), page=1, page_size=0, raw={})
    if not isinstance(lvs, dict):
        return LevelPage(levels=(), page=1, page_size=0, raw={"lvs": lvs})

    nodes = coerce_level_nodes(lvs.get("lv"))
    levels = tuple(Level.from_xml_dict(node) for node in nodes)
    return LevelPage(
        levels=levels,
        page=_as_int(lvs.get("@pg"), default=1),
        page_size=_as_int(lvs.get("@pp"), default=len(levels)),
        raw=lvs,
    )


def unique_users_from_levels(levels: Sequence[Level]) -> tuple[User, ...]:
    """Return distinct authors in first-seen order."""
    seen: set[tuple[int | None, str | None]] = set()
    users: list[User] = []
    for level in levels:
        key = (level.author.id, level.author.username)
        if key in seen:
            continue
        seen.add(key)
        users.append(level.author)
    return tuple(users)
