"""User search and profile operations."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterator

from .constants import (
    LEVEL_ENDPOINT,
    PROFILE_FAVS_PATH,
    PROFILE_LEVELS_PATH,
    PROFILE_PATH,
    SortBy,
    Uploaded,
)
from .models import (
    LevelPage,
    ProfileLevelPage,
    User,
    UserProfile,
    UserReplayPage,
    parse_level_page,
    unique_users_from_levels,
)
from .parsing import parse_profile_html, parse_profile_levels_html
from .validate import enum_value, require_positive_int

if TYPE_CHECKING:
    from .http import HttpClient
    from .levels import LevelsAPI
    from .replays import ReplaysAPI


@dataclass(frozen=True, slots=True)
class UserSearchResult:
    """Result of an author/username search.

    The Totaljerkface ``search_by_user`` action returns **levels** whose author
    name matches the query (same shape as level search). This result exposes
    both those levels and the distinct authors found in the page.
    """

    query: str
    users: tuple[User, ...]
    levels: LevelPage

    def __iter__(self) -> Iterator[User]:
        return iter(self.users)

    def __len__(self) -> int:
        return len(self.users)


class UsersAPI:
    """User-oriented helpers built on verified profile HTML and level search."""

    def __init__(self, http: HttpClient, levels: LevelsAPI, replays: ReplaysAPI) -> None:
        self._http = http
        self._levels = levels
        self._replays = replays

    def search(
        self,
        username: str,
        *,
        sort_by: SortBy | str = SortBy.NEWEST,
        uploaded: Uploaded | str = Uploaded.ANYTIME,
        page: int = 1,
    ) -> UserSearchResult:
        """Search authors by username via ``action=search_by_user``.

        Preserves the original project's author search. Live confirmation of
        non-empty bodies was interrupted by throttling/Cloudflare after the
        successful ``search_by_name`` probe window; the request shape matches
        the verified level search parameters.
        """
        result = self._levels.search(
            username,
            by="user",
            sort_by=sort_by,
            uploaded=uploaded,
            page=page,
        )
        users = unique_users_from_levels(result.levels)
        return UserSearchResult(query=username.strip(), users=users, levels=result)

    def get(self, user_id: int | str) -> UserProfile:
        """Fetch a user profile page by numeric id.

        Live-verified: ``GET /profile.tjf?uid=2`` returns HTML with username
        header and profile table fields.
        """
        uid = require_positive_int(user_id, "user_id")
        html = self._http.get_text(PROFILE_PATH, params={"uid": uid})
        return parse_profile_html(html, uid)

    def replays(self, user_id: int | str) -> UserReplayPage:
        """List public replays created by a user.

        Live-verified via ``GET /profile_replays.tjf?uid=2``. Each row includes
        the replay rating shown on that page.
        """
        return self._replays.for_user(user_id)

    def created_levels(self, user_id: int | str) -> ProfileLevelPage:
        """List levels published by a user from ``profile_levels.tjf``.

        Live-verified: ``GET /profile_levels.tjf?uid=2`` returns name, displayed
        rating, created date, and ``level_id``. A user with no published levels
        returns an empty page. This HTML list is separate from
        :meth:`levels`, which calls ``get_pub_by_user``.
        """
        uid = require_positive_int(user_id, "user_id")
        html = self._http.get_text(PROFILE_LEVELS_PATH, params={"uid": uid})
        return parse_profile_levels_html(html, uid, kind="created")

    def favorites(self, user_id: int | str) -> ProfileLevelPage:
        """List a user's favorite levels from ``profile_favs.tjf``.

        Live-verified: ``GET /profile_favs.tjf?uid=2`` returns the same row
        shape as the created-levels page, including the displayed rating.
        """
        uid = require_positive_int(user_id, "user_id")
        html = self._http.get_text(PROFILE_FAVS_PATH, params={"uid": uid})
        return parse_profile_levels_html(html, uid, kind="favorites")

    def download(self, user_id: int | str, path: str | Path | None = None) -> dict[str, Any]:
        """Download a user's public profile, levels, replays, and favorites.

        When ``path`` is given, the snapshot is written as JSON.
        """
        uid = require_positive_int(user_id, "user_id")
        profile = self.get(uid)
        created = self.created_levels(uid)
        replays = self.replays(uid)
        favorites = self.favorites(uid)
        payload: dict[str, Any] = {
            "user_id": uid,
            "username": profile.username or created.username or replays.username,
            "profile": {
                "active": profile.active,
                "date_joined": profile.date_joined.isoformat() if profile.date_joined else None,
                "website": profile.website,
                "location": profile.location,
                "gender": profile.gender,
            },
            "created_levels": [_profile_level_dict(level) for level in created],
            "replays": [
                {
                    "id": replay.id,
                    "level_name": replay.level_name,
                    "rating": replay.rating,
                    "created_at": replay.created_at.isoformat() if replay.created_at else None,
                    "url": replay.url,
                }
                for replay in replays
            ],
            "favorites": [_profile_level_dict(level) for level in favorites],
        }
        if path is not None:
            Path(path).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return payload

    def levels(
        self,
        user_id: int | str,
        *,
        sort_by: SortBy | str = SortBy.NEWEST,
        uploaded: Uploaded | str = Uploaded.ANYTIME,
        page: int = 1,
    ) -> LevelPage:
        """List public uploads for a user id via ``action=get_pub_by_user``.

        .. warning::
           This action was probed live but only empty/Cloudflare responses were
           captured in this environment. It is exposed for completeness with the
           community-standard parameter names; treat results cautiously until
           you confirm against the live API from your network.
        """
        uid = require_positive_int(user_id, "user_id")
        page_n = require_positive_int(page, "page")
        payload = {
            "action": "get_pub_by_user",
            "user_id": uid,
            "page": page_n,
            "sortby": enum_value(sort_by, SortBy),
            "uploaded": enum_value(uploaded, Uploaded),
        }
        parsed = self._http.post_xml(LEVEL_ENDPOINT, payload)
        if not parsed:
            return LevelPage(levels=(), page=page_n, page_size=0, raw={})
        return parse_level_page(parsed)


def _profile_level_dict(level: object) -> dict[str, Any]:
    from .models import ProfileLevel

    if not isinstance(level, ProfileLevel):
        raise TypeError("expected ProfileLevel")
    return {
        "id": level.id,
        "name": level.name,
        "rating": level.rating,
        "created_at": level.created_at.isoformat() if level.created_at else None,
        "url": level.url,
    }
