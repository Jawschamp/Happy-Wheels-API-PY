"""Public news listing operations."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from .constants import NEWS_PATH
from .models import NewsPage, NewsPost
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

    def download(self, path: str | Path | None = None) -> tuple[NewsPost, ...]:
        """Download every news page.

        When ``path`` is given, the posts are written as JSON, including each
        post's comment count and comments URL.
        """
        first = self.list(page=1)
        posts = list(first.posts)
        for page_n in range(2, first.total_pages + 1):
            posts.extend(self.list(page=page_n).posts)
        result = tuple(posts)
        if path is not None:
            payload = [
                {
                    "id": post.id,
                    "title": post.title,
                    "author": post.author,
                    "published_at": post.published_at.isoformat() if post.published_at else None,
                    "body": post.body,
                    "comment_count": post.comment_count,
                    "comments_url": post.comments_url,
                }
                for post in result
            ]
            Path(path).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return result
