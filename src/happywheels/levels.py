"""Level search and listing operations."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .constants import LEVEL_ENDPOINT, SearchBy, SortBy, Uploaded
from .exceptions import NotFoundError
from .models import Level, LevelPage, parse_level_page
from .validate import enum_value, require_nonempty_string, require_positive_int

if TYPE_CHECKING:
    from .http import HttpClient


class LevelsAPI:
    """Level-oriented Totaljerkface operations backed by `get_level.hw`."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def search(
        self,
        query: str,
        *,
        by: SearchBy | str = SearchBy.NAME,
        sort_by: SortBy | str = SortBy.NEWEST,
        uploaded: Uploaded | str = Uploaded.ANYTIME,
        page: int = 1,
    ) -> LevelPage:
        """Search levels by name or author username.

        Live-verified: ``action=search_by_name`` with ``sortby`` in
        ``newest|oldest|rating`` and ``uploaded`` in ``anytime|month`` returned
        XML level lists. ``search_by_user`` uses the same parameter shape
        (preserved from the original project; live confirmation was interrupted
        by throttling/Cloudflare after the successful probe window).

        Args:
            query: Search term (`sterm`).
            by: ``name`` → `search_by_name`; ``user`` → `search_by_user`.
            sort_by: Server-side sort key.
            uploaded: Recency filter window.
            page: 1-based page index (`page` form field).
        """
        term = require_nonempty_string(query, "query")
        page_n = require_positive_int(page, "page")
        search_by = enum_value(by, SearchBy)
        payload = {
            "action": f"search_by_{search_by}",
            "sterm": term,
            "page": page_n,
            "sortby": enum_value(sort_by, SortBy),
            "uploaded": enum_value(uploaded, Uploaded),
        }
        parsed = self._http.post_xml(LEVEL_ENDPOINT, payload)
        if not parsed:
            return LevelPage(levels=(), page=page_n, page_size=0, raw={})
        return parse_level_page(parsed)

    def popular(
        self,
        *,
        uploaded: Uploaded | str = Uploaded.ANYTIME,
        page: int = 1,
    ) -> LevelPage:
        """List levels sorted by play count via ``action=get_all``.

        Live-verified: ``get_all`` + ``sortby=plays`` + ``uploaded=anytime``
        returned a 500-level XML page. There is no distinct ``trending`` action
        on the server (probed; empty responses).
        """
        return self.browse(sort_by=SortBy.PLAYS, uploaded=uploaded, page=page)

    def browse(
        self,
        *,
        sort_by: SortBy | str = SortBy.PLAYS,
        uploaded: Uploaded | str = Uploaded.ANYTIME,
        page: int = 1,
    ) -> LevelPage:
        """Browse levels without a search term using ``action=get_all``.

        Only ``sortby=plays`` + ``uploaded=anytime`` was live-verified with a
        non-empty body in this environment. Other combinations are forwarded
        unchanged but may return empty results.
        """
        page_n = require_positive_int(page, "page")
        payload = {
            "action": "get_all",
            "page": page_n,
            "sortby": enum_value(sort_by, SortBy),
            "uploaded": enum_value(uploaded, Uploaded),
        }
        parsed = self._http.post_xml(LEVEL_ENDPOINT, payload)
        if not parsed:
            return LevelPage(levels=(), page=page_n, page_size=0, raw={})
        return parse_level_page(parsed)

    def get(self, level_id: int | str) -> Level:
        """Fetch a single level by id using ``action=get_level``.

        .. warning::
           This action was POSTed live but only empty HTTP 200 / Cloudflare 403
           bodies were observed in the probe window (likely throttling). The
           method is included because it targets the same verified endpoint and
           the ``level_id`` parameter used by community clients. Successful
           bodies are parsed with the same ``<lv>`` schema observed in search
           results. Raises :class:`NotFoundError` when the response contains no
           level.
        """
        lid = require_positive_int(level_id, "level_id")
        parsed = self._http.post_xml(
            LEVEL_ENDPOINT,
            {"action": "get_level", "level_id": lid},
            use_cache=True,
        )
        page = parse_level_page(parsed) if parsed else LevelPage(levels=(), page=1, page_size=0, raw={})
        if not page.levels:
            raise NotFoundError(f"Level {lid} not found (empty API response)")
        return page.levels[0]
