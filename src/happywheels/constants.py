"""Constants derived from live responses and documented site conventions."""

from __future__ import annotations

from enum import Enum

DEFAULT_BASE_URL = "https://totaljerkface.com"
LEVEL_ENDPOINT = "/get_level.hw"
PROFILE_PATH = "/profile.tjf"

# Observed page size in successful <lvs pp="500"> responses.
DEFAULT_PAGE_SIZE = 500

# Character index mapping used by community clients and consistent with `@pc`
# values seen in live level XML. Index 0 appears on many published levels.
CHARACTERS: tuple[str, ...] = (
    "All",
    "Wheelchair Guy",
    "Segway Guy",
    "Irresponsible Dad",
    "Effective Shopper",
    "Moped Couple",
    "Lawnmower Man",
    "Explorer Guy",
    "Santa Claus",
    "Pogostick Man",
    "Irresponsible Mom",
    "Helicopter Man",
)


class SortBy(str, Enum):
    """Known `sortby` values used by `get_level.hw` list/search actions."""

    NEWEST = "newest"
    OLDEST = "oldest"
    PLAYS = "plays"
    RATING = "rating"


class Uploaded(str, Enum):
    """Known `uploaded` window values used by `get_level.hw`."""

    TODAY = "today"
    WEEK = "week"
    MONTH = "month"
    ANYTIME = "anytime"


class SearchBy(str, Enum):
    """Search target for level listing actions."""

    NAME = "name"
    USER = "user"
