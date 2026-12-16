"""Public news comment download operations."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from .constants import NEWS_COMMENTS_PATH
from .models import CommentPage, NewsComment
from .parsing import parse_news_comments_html
from .validate import require_positive_int

if TYPE_CHECKING:
    from .http import HttpClient


class CommentsAPI:
    """Download public comments from news threads.

    Happy Wheels stores the note left with a saved replay as replay metadata.
    Site discussion comments are the news comment pages.
    """

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def for_news(self, news_id: int | str, *, page: int = 1) -> CommentPage:
        """Fetch one page of comments for a news post.

        Live-verified: ``GET /news_comments.tjf?nid=92`` and ``pg=1`` return
        comment rows with author, profile id, date, and text. Pagination is
        0-based, so caller ``page=1`` omits ``pg`` or can send ``pg=0``, and
        ``page=2`` sends ``pg=1``.
        """
        nid = require_positive_int(news_id, "news_id")
        page_n = require_positive_int(page, "page")
        params: dict[str, int] = {"nid": nid}
        if page_n > 1:
            params["pg"] = page_n - 1
        html = self._http.get_text(NEWS_COMMENTS_PATH, params=params)
        return parse_news_comments_html(html, news_id=nid, page=page_n)

    def download(
        self,
        news_id: int | str,
        path: str | Path | None = None,
    ) -> tuple[NewsComment, ...]:
        """Download every comment page for a news post.

        Pages are requested in order until the pagination buttons on the first
        page are exhausted. When ``path`` is given, the comments are written as
        JSON.
        """
        nid = require_positive_int(news_id, "news_id")
        first = self.for_news(nid, page=1)
        comments = list(first.comments)
        for page_n in range(2, first.total_pages + 1):
            comments.extend(self.for_news(nid, page=page_n).comments)
        result = tuple(comments)
        if path is not None:
            payload = {
                "news_id": nid,
                "title": first.post.title if first.post is not None else None,
                "comments": [
                    {
                        "author_id": comment.author.id,
                        "author": comment.author.username,
                        "posted_at": comment.posted_at.isoformat() if comment.posted_at else None,
                        "body": comment.body,
                    }
                    for comment in result
                ],
            }
            Path(path).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return result
