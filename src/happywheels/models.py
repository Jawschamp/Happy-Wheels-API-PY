"""Structured response models for Happy Wheels API data."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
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
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%m/%d/%y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    parsed = _parse_datetime(text)
    return parsed.date() if parsed is not None else None


def _parse_datetime(value: Any) -> datetime | None:
    """Parse replay timestamps. The Flash client reads `YYYY-MM-DD HH:MM:SS`."""
    text = _as_optional_str(value)
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def character_name(index: int) -> str:
    """Return the character label for a level `@pc` index."""
    if 0 <= index < len(CHARACTERS):
        return CHARACTERS[index]
    return f"Unknown({index})"


def average_rating(weighted_rating: float, votes: int) -> float:
    """Convert the API weighted rating into the 0-5 average the game displays.

    The Flash client starts from a prior of 10 votes at 2.5, then clamps the
    result to ``[0, 5]``. ``Level.rating`` and ``Replay.rating`` stay the raw
    weighted ``@rg`` value.
    """
    if votes <= 0:
        return 0.0
    prior_votes = 10.0
    prior_mean = 2.5
    raw = (weighted_rating - prior_mean * prior_votes / (votes + prior_votes)) / (
        votes / (votes + prior_votes)
    )
    return min(5.0, max(raw, 0.0))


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
    def average_rating(self) -> float:
        """Displayed 0-5 rating derived from weighted ``rating`` and ``votes``."""
        return average_rating(self.rating, self.votes)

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


def _xml_text(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("#text")
    return _as_optional_str(value)


def coerce_replay_nodes(value: Any) -> list[dict[str, Any]]:
    """Normalize xmltodict `rp` value (dict, list, or missing) to a list of dicts."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        return [value]
    return []


@dataclass(frozen=True, slots=True)
class Replay:
    """Replay metadata from `replay.hw`.

    `comment` is the text stored on the replay (`uc`). Completion uses the
    community threshold: frame counts below 6000 are treated as a finish, and
    seconds are `frames / 30`.
    """

    id: int
    level_id: int | None
    author: User
    comment: str | None = None
    created_at: datetime | None = None
    character_id: int = 0
    votes: int = 0
    views: int = 0
    rating: float = 0.0
    frames: int = 0
    architecture: str | None = None
    version: float | None = None
    level: Level | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def character(self) -> str:
        return character_name(self.character_id)

    @property
    def average_rating(self) -> float:
        """Displayed 0-5 rating derived from weighted ``rating`` and ``votes``."""
        return average_rating(self.rating, self.votes)

    @property
    def completed(self) -> bool:
        return 0 < self.frames < 6000

    @property
    def completion_seconds(self) -> float | None:
        if not self.completed:
            return None
        return round(self.frames / 30, 2)

    @property
    def url(self) -> str:
        return f"https://totaljerkface.com/happy_wheels.tjf?replay_id={self.id}"

    @classmethod
    def from_xml_dict(cls, data: dict[str, Any], *, level: Level | None = None) -> Replay:
        level_id = _as_int(data.get("@li") or data.get("li")) or None
        version_raw = data.get("@vr") or data.get("vr")
        version = None if version_raw in (None, "") else _as_float(version_raw)
        return cls(
            id=_as_int(data.get("@id") or data.get("id")),
            level_id=level_id if level_id else (level.id if level is not None else None),
            author=User(
                id=_as_int(data.get("@ui") or data.get("ui")) or None,
                username=_as_optional_str(data.get("@un") or data.get("un")),
            ),
            comment=_xml_text(data.get("uc")),
            created_at=_parse_datetime(data.get("@dc") or data.get("dc")),
            character_id=_as_int(data.get("@pc") or data.get("pc")),
            votes=_as_int(data.get("@vs") or data.get("vs")),
            views=_as_int(data.get("@vw") or data.get("vw")),
            rating=_as_float(data.get("@rg") or data.get("rg")),
            frames=_as_int(data.get("@ct") or data.get("ct")),
            architecture=_as_optional_str(data.get("@ar") or data.get("ar")),
            version=version,
            level=level,
            raw=dict(data),
        )


@dataclass(frozen=True, slots=True)
class ReplayPage:
    """A set of replay metadata records for one level."""

    replays: tuple[Replay, ...]
    page: int = 1
    level_id: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    def __iter__(self) -> Iterator[Replay]:
        return iter(self.replays)

    def __len__(self) -> int:
        return len(self.replays)

    def __getitem__(self, index: int) -> Replay:
        return self.replays[index]

    @property
    def is_empty(self) -> bool:
        return not self.replays


@dataclass(frozen=True, slots=True)
class ReplayDownload:
    """Binary replay download split from `get_cmb_records`.

    The server body is a big-endian int32 recording length, then the replay
    recording, then the encrypted level record. The level record is returned
    as received; this client does not decrypt it.
    """

    replay_id: int
    level_id: int
    recording: bytes
    level_record: bytes
    raw: bytes = field(repr=False)

    def save(self, path: str | Path) -> Path:
        """Write the replay recording bytes to `path`."""
        target = Path(path)
        target.write_bytes(self.recording)
        return target


@dataclass(frozen=True, slots=True)
class UserReplay:
    """One row from a user's public replay list HTML."""

    id: int
    level_name: str
    rating: float
    created_at: date | None
    user_id: int

    @property
    def url(self) -> str:
        return f"https://totaljerkface.com/happy_wheels.tjf?replay_id={self.id}"


@dataclass(frozen=True, slots=True)
class ProfileLevel:
    """One level row from a profile levels or favorites page.

    The rating column on those pages is the displayed rating, not the weighted
    ``@rg`` value from level XML.
    """

    id: int
    name: str
    rating: float
    created_at: date | None
    user_id: int

    @property
    def url(self) -> str:
        return f"https://totaljerkface.com/happy_wheels.tjf?level_id={self.id}"


@dataclass(frozen=True, slots=True)
class ProfileLevelPage:
    """Level rows scraped from `profile_levels.tjf` or `profile_favs.tjf`."""

    user_id: int
    username: str
    levels: tuple[ProfileLevel, ...]
    kind: str = "created"

    def __iter__(self) -> Iterator[ProfileLevel]:
        return iter(self.levels)

    def __len__(self) -> int:
        return len(self.levels)

    def __getitem__(self, index: int) -> ProfileLevel:
        return self.levels[index]


@dataclass(frozen=True, slots=True)
class UserReplayPage:
    """Replay rows scraped from `profile_replays.tjf`."""

    user_id: int
    username: str
    replays: tuple[UserReplay, ...]

    def __iter__(self) -> Iterator[UserReplay]:
        return iter(self.replays)

    def __len__(self) -> int:
        return len(self.replays)

    def __getitem__(self, index: int) -> UserReplay:
        return self.replays[index]


@dataclass(frozen=True, slots=True)
class NewsPost:
    """One post from the public news listing."""

    id: int
    title: str
    author: str
    published_at: date | None
    body: str
    comment_count: int

    @property
    def comments_url(self) -> str:
        return f"https://totaljerkface.com/news_comments.tjf?nid={self.id}"


@dataclass(frozen=True, slots=True)
class NewsPage:
    """A page of news posts. Caller pages are 1-based; the site uses `pg` from 0."""

    posts: tuple[NewsPost, ...]
    page: int = 1
    total_pages: int = 1

    def __iter__(self) -> Iterator[NewsPost]:
        return iter(self.posts)

    def __len__(self) -> int:
        return len(self.posts)

    def __getitem__(self, index: int) -> NewsPost:
        return self.posts[index]


@dataclass(frozen=True, slots=True)
class NewsComment:
    """One public comment on a news post."""

    author: User
    posted_at: date | None
    body: str


@dataclass(frozen=True, slots=True)
class CommentPage:
    """One page of news comments, plus the news post those comments belong to."""

    news_id: int
    page: int
    total_pages: int
    post: NewsPost | None
    comments: tuple[NewsComment, ...]

    def __iter__(self) -> Iterator[NewsComment]:
        return iter(self.comments)

    def __len__(self) -> int:
        return len(self.comments)

    def __getitem__(self, index: int) -> NewsComment:
        return self.comments[index]


def parse_replay_page(parsed: dict[str, Any], *, page: int = 1, level_id: int | None = None) -> ReplayPage:
    """Parse a `get_all_by_level` document. The game reads `<rp>` nodes."""
    root = parsed.get("rps")
    if isinstance(root, dict):
        nodes = coerce_replay_nodes(root.get("rp"))
        raw = root
    else:
        nodes = coerce_replay_nodes(parsed.get("rp"))
        raw = parsed
    replays = tuple(Replay.from_xml_dict(node) for node in nodes)
    return ReplayPage(replays=replays, page=page, level_id=level_id, raw=raw if isinstance(raw, dict) else {})


def parse_combined_replay(parsed: dict[str, Any]) -> Replay:
    """Parse `get_combined` metadata. Accepts `<combined_data>` or a bare lv/rp root."""
    root = parsed.get("combined_data")
    if not isinstance(root, dict):
        root = parsed
    replay_nodes = coerce_replay_nodes(root.get("rp"))
    level_nodes = coerce_level_nodes(root.get("lv"))
    if not replay_nodes:
        raise ValueError("combined replay XML did not contain a replay record")
    level = Level.from_xml_dict(level_nodes[0]) if level_nodes else None
    return Replay.from_xml_dict(replay_nodes[0], level=level)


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
