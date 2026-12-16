"""User search and profile operations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterator

from .constants import LEVEL_ENDPOINT, PROFILE_PATH, SortBy, Uploaded
from .models import (
    LevelPage,
    User,
    UserProfile,
    UserReplayPage,
    parse_level_page,
    unique_users_from_levels,
)
from .parsing import parse_profile_html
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

        Live-verified via ``GET /profile_replays.tjf?uid=2``.
        """
        return self._replays.for_user(user_id)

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
