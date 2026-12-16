"""Public news listing operations."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .constants import NEWS_PATH
from .models import NewsPage
from .parsing import parse_news_html
from .validate import require_positive_int

if TYPE_CHECKING:
    from .http import HttpClient


class NewsAPI:
    """News posts from `news.tjf`. Comment threads are listed separately."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def list(self, *, page: int = 1) -> NewsPage:
        """List news posts.

        Live-verified: ``GET /news.tjf`` returns posts with title, author, date,
        body, and a comment count linking to ``news_comments.tjf``. Pagination
        uses a 0-based ``pg`` query value; caller ``page=1`` requests ``pg=0``,
        and ``page=2`` requests ``pg=1``.
        """
        page_n = require_positive_int(page, "page")
        params = {"pg": page_n - 1} if page_n > 1 else None
        html = self._http.get_text(NEWS_PATH, params=params)
        return parse_news_html(html, page=page_n)
