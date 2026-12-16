"""HTML/XML helpers that are not model construction."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Any

from .exceptions import NotFoundError, ParseError, preview
from .models import (
    CommentPage,
    NewsComment,
    NewsPage,
    NewsPost,
    ProfileLevel,
    ProfileLevelPage,
    User,
    UserProfile,
    UserReplay,
    UserReplayPage,
    _as_float,
    _parse_date,
)


class _ProfileHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_header = False
        self._header_depth = 0
        self._in_td = False
        self._td_depth = 0
        self._current_td: list[str] = []
        self._row_cells: list[str] = []
        self._current_header_chunks: list[str] = []
        self.headers: list[str] = []
        self.rows: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {k: (v or "") for k, v in attrs}
        if tag == "div" and attrs_dict.get("class") == "header" and not self._in_header:
            self._in_header = True
            self._header_depth = 1
            self._current_header_chunks = []
            return
        if self._in_header and tag == "div":
            self._header_depth += 1
        if tag == "tr":
            self._row_cells = []
        if tag == "td":
            self._in_td = True
            self._td_depth = 1
            self._current_td = []
        elif self._in_td and tag == "td":
            self._td_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self._in_header and tag == "div":
            self._header_depth -= 1
            if self._header_depth <= 0:
                self._in_header = False
                text = " ".join("".join(self._current_header_chunks).split())
                if text:
                    self.headers.append(text)
                self._current_header_chunks = []
        if tag == "td" and self._in_td:
            self._td_depth -= 1
            if self._td_depth <= 0:
                self._in_td = False
                self._row_cells.append("".join(self._current_td).strip())
                self._current_td = []
        if tag == "tr" and len(self._row_cells) >= 2:
            key = self._row_cells[0].rstrip(":").strip()
            value = self._row_cells[1].strip()
            if key:
                self.rows.append((key, value))
            self._row_cells = []

    def handle_data(self, data: str) -> None:
        if self._in_header:
            self._current_header_chunks.append(data)
        if self._in_td:
            self._current_td.append(data)


def parse_profile_html(html: str, user_id: int) -> UserProfile:
    """Parse a `profile.tjf` HTML document into a UserProfile."""
    if not html or not html.strip():
        raise ParseError("Empty profile HTML", body_preview="")

    inactive = "account is not active" in html.lower()
    parser = _ProfileHTMLParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception as exc:  # noqa: BLE001
        raise ParseError(f"Failed to parse profile HTML: {exc}", body_preview=preview(html)) from exc

    if inactive or any(h.lower().startswith("this user's account is not active") for h in parser.headers):
        return UserProfile(id=user_id, username="", active=False)

    header = ""
    username = ""
    for candidate in parser.headers:
        match = re.match(r"^(.*?)'s Profile\s*$", candidate)
        if match:
            header = candidate
            username = match.group(1).strip()
            break
    if not username and parser.headers:
        # Fall back to the first non-sidebar header if the expected pattern is absent.
        header = parser.headers[0]
        username = header.strip()
    if not username:
        raise NotFoundError(f"No profile header found for user id {user_id}")

    raw = {k.lower(): v for k, v in parser.rows}
    return UserProfile(
        id=user_id,
        username=username,
        active=True,
        date_joined=_parse_date(raw.get("date joined")),
        website=raw.get("website") or None,
        location=raw.get("location") or None,
        gender=raw.get("gender") or None,
        raw=raw,
    )


def require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ParseError(f"Expected dict for {label}, got {type(value).__name__}")
    return value


def _collapse_text(chunks: list[str]) -> str:
    text = html.unescape("".join(chunks)).replace("\r", "")
    lines = [" ".join(line.split()) for line in text.split("\n")]
    paragraphs: list[str] = []
    blank = False
    for line in lines:
        if not line:
            blank = True
            continue
        if blank and paragraphs:
            paragraphs.append("")
        paragraphs.append(line)
        blank = False
    return "\n".join(paragraphs).strip()


def _page_count(html_text: str) -> int:
    pages = [int(value) for value in re.findall(r"[?&']pg=(\d+)", html_text)]
    # Buttons also use `?pg=0` inside onclick strings without a leading ? or &
    # when the pattern is `+ '?pg=0'`. The regex above still matches `?pg=`.
    if not pages:
        pages = [int(value) for value in re.findall(r"pg=(\d+)", html_text)]
    if not pages:
        return 1
    return max(pages) + 1


class _NewsHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.posts: list[NewsPost] = []
        self._in_section = False
        self._section_depth = 0
        self._capture: str | None = None
        self._chunks: list[str] = []
        self._nid: int | None = None
        self._title = ""
        self._author = ""
        self._published: str = ""
        self._body = ""
        self._comment_count = 0
        self._in_body = False
        self._body_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key: (value or "") for key, value in attrs}
        classes = attrs_dict.get("class", "").split()
        if tag == "div" and "section" in classes and not self._in_section:
            self._in_section = True
            self._section_depth = 1
            self._nid = None
            self._title = ""
            self._author = ""
            self._published = ""
            self._body = ""
            self._comment_count = 0
            return
        if self._in_section and tag == "div":
            self._section_depth += 1
        if not self._in_section:
            return
        if tag == "a":
            match = re.search(r"news_comments\.tjf\?nid=(\d+)", attrs_dict.get("href", ""))
            if match and self._nid is None:
                self._nid = int(match.group(1))
        if tag == "span" and "title" in classes:
            self._capture = "title"
            self._chunks = []
        elif tag == "span" and "sub" in classes:
            self._capture = "sub"
            self._chunks = []
        elif tag == "div" and "news_item_body" in classes:
            self._in_body = True
            self._body_depth = 1
            self._chunks = []
        elif self._in_body and tag == "div":
            self._body_depth += 1
        elif tag == "div" and "comments_area" in classes:
            self._capture = "comments"
            self._chunks = []
        if self._in_body and tag == "br":
            self._chunks.append("\n")
        if self._in_body and tag == "li":
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._capture and tag in {"span", "div"}:
            text = _collapse_text(self._chunks)
            if self._capture == "title":
                self._title = text
            elif self._capture == "sub":
                match = re.match(r"By\s+(.*?)\s+on\s+(.+)$", text)
                if match:
                    self._author = match.group(1).strip()
                    self._published = match.group(2).strip()
            elif self._capture == "comments":
                match = re.search(r"(\d+)\s+comments?", text, re.IGNORECASE)
                if match:
                    self._comment_count = int(match.group(1))
            self._capture = None
            self._chunks = []
        if self._in_body and tag == "div":
            self._body_depth -= 1
            if self._body_depth <= 0:
                self._in_body = False
                self._body = _collapse_text(self._chunks)
                self._chunks = []
        if self._in_section and tag == "div":
            self._section_depth -= 1
            if self._section_depth <= 0:
                self._in_section = False
                if self._nid is not None and self._title:
                    self.posts.append(
                        NewsPost(
                            id=self._nid,
                            title=self._title,
                            author=self._author,
                            published_at=_parse_date(self._published),
                            body=self._body,
                            comment_count=self._comment_count,
                        )
                    )

    def handle_data(self, data: str) -> None:
        if self._capture or self._in_body:
            self._chunks.append(data)


def parse_news_html(html_text: str, *, page: int = 1) -> NewsPage:
    """Parse `news.tjf` HTML into a NewsPage."""
    if not html_text or not html_text.strip():
        raise ParseError("Empty news HTML", body_preview="")
    parser = _NewsHTMLParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception as exc:
        raise ParseError(f"Failed to parse news HTML: {exc}", body_preview=preview(html_text)) from exc
    if not parser.posts and "News" not in html_text:
        raise ParseError("News page did not contain the expected listing markup", body_preview=preview(html_text))
    return NewsPage(posts=tuple(parser.posts), page=page, total_pages=_page_count(html_text))


class _CommentHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page_label = ""
        self.post_title = ""
        self.post_author = ""
        self.post_date = ""
        self.post_body = ""
        self.comments: list[NewsComment] = []
        self._capture: str | None = None
        self._chunks: list[str] = []
        self._in_post = False
        self._in_comment = False
        self._depth = 0
        self._in_body = False
        self._body_depth = 0
        self._comment_author = ""
        self._comment_uid: int | None = None
        self._comment_date = ""
        self._saw_comments_header = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key: (value or "") for key, value in attrs}
        classes = attrs_dict.get("class", "").split()
        if tag == "div" and "header" in classes and not self._capture:
            self._capture = "header"
            self._chunks = []
            self._depth = 1
            return
        if self._capture == "header" and tag == "div":
            self._depth += 1
        if tag == "div" and classes == ["forum_area"] and not self._in_comment:
            self._in_post = True
            self._depth = 1
            return
        if tag == "div" and "force_wrap" in classes:
            self._in_comment = True
            self._depth = 1
            self._comment_author = ""
            self._comment_uid = None
            self._comment_date = ""
            self._chunks = []
            return
        if (self._in_post or self._in_comment) and tag == "div":
            self._depth += 1
        if self._in_post and tag == "span" and "title" in classes:
            self._capture = "post_title"
            self._chunks = []
        elif (self._in_post or self._in_comment) and tag == "i" and "sub" in classes:
            self._capture = "sub"
            self._chunks = []
        elif self._in_comment and tag == "a":
            match = re.search(r"uid=(\d+)", attrs_dict.get("href", ""))
            if match:
                self._comment_uid = int(match.group(1))
        elif self._in_post and tag == "div" and "news_item_body" in classes:
            self._in_body = True
            self._body_depth = 1
            self._chunks = []
        elif self._in_body and tag == "div":
            self._body_depth += 1
        if (self._in_body or self._in_comment) and tag == "br":
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if self._capture == "header" and tag == "div":
            self._depth -= 1
            if self._depth <= 0:
                label = _collapse_text(self._chunks)
                if label.lower().startswith("comments"):
                    self.page_label = label
                    self._saw_comments_header = True
                self._capture = None
                self._chunks = []
        elif self._capture in {"post_title", "sub"} and tag in {"span", "i"}:
            text = _collapse_text(self._chunks)
            if self._capture == "post_title":
                self.post_title = text
            elif self._in_comment:
                match = re.match(r"By\s+(.*?)\s+on\s+(.+)$", text)
                if match:
                    self._comment_author = match.group(1).strip()
                    self._comment_date = match.group(2).strip()
            else:
                match = re.match(r"By\s+(.*?)\s+on\s+(.+)$", text)
                if match:
                    self.post_author = match.group(1).strip()
                    self.post_date = match.group(2).strip()
            self._capture = None
            self._chunks = []
        if self._in_body and tag == "div":
            self._body_depth -= 1
            if self._body_depth <= 0:
                self._in_body = False
                self.post_body = _collapse_text(self._chunks)
                self._chunks = []
        if (self._in_post or self._in_comment) and tag == "div":
            self._depth -= 1
            if self._in_comment and self._depth <= 0:
                body = _collapse_text(self._chunks)
                self.comments.append(
                    NewsComment(
                        author=User(id=self._comment_uid, username=self._comment_author or None),
                        posted_at=_parse_date(self._comment_date),
                        body=body,
                    )
                )
                self._in_comment = False
                self._chunks = []
            elif self._in_post and self._depth <= 0:
                self._in_post = False

    def handle_data(self, data: str) -> None:
        if self._capture or self._in_body or self._in_comment:
            # The byline is captured separately and should not become comment text.
            if self._in_comment and self._capture is None and not self._comment_author:
                return
            self._chunks.append(data)


def parse_news_comments_html(html_text: str, *, news_id: int, page: int = 1) -> CommentPage:
    """Parse `news_comments.tjf` HTML into a CommentPage."""
    if not html_text or not html_text.strip():
        raise ParseError("Empty news comments HTML", body_preview="")
    parser = _CommentHTMLParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception as exc:
        raise ParseError(
            f"Failed to parse news comments HTML: {exc}",
            body_preview=preview(html_text),
        ) from exc
    if not parser._saw_comments_header:
        raise NotFoundError(f"No comments page found for news id {news_id}")
    page_match = re.search(r"Page\s+(\d+)", parser.page_label)
    shown_page = int(page_match.group(1)) if page_match else page
    post = None
    if parser.post_title:
        post = NewsPost(
            id=news_id,
            title=parser.post_title,
            author=parser.post_author,
            published_at=_parse_date(parser.post_date),
            body=parser.post_body,
            comment_count=0,
        )
    return CommentPage(
        news_id=news_id,
        page=shown_page,
        total_pages=_page_count(html_text),
        post=post,
        comments=tuple(parser.comments),
    )


class _UserReplayHTMLParser(HTMLParser):
    def __init__(self, user_id: int) -> None:
        super().__init__(convert_charrefs=True)
        self.user_id = user_id
        self.username = ""
        self.replays: list[UserReplay] = []
        self._in_header = False
        self._header_chunks: list[str] = []
        self._in_row = False
        self._row_depth = 0
        self._cells: list[str] = []
        self._cell_chunks: list[str] = []
        self._in_cell = False
        self._replay_id: int | None = None
        self._level_name = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key: (value or "") for key, value in attrs}
        classes = attrs_dict.get("class", "").split()
        if tag == "span" and "profile_pink" in classes:
            self._in_header = True
            self._header_chunks = []
        if tag == "li" and "white_li" in classes:
            self._in_row = True
            self._row_depth = 1
            self._cells = []
            self._replay_id = None
            self._level_name = ""
            return
        if self._in_row and tag == "li":
            self._row_depth += 1
        if self._in_row and tag == "div" and "center_text" in classes:
            self._in_cell = True
            self._cell_chunks = []
        if self._in_row and tag == "span" and "profile_list" in classes:
            self._capture_level = True
        if self._in_row and tag == "a":
            match = re.search(r"replay_id=(\d+)", attrs_dict.get("href", ""))
            if match:
                self._replay_id = int(match.group(1))

    def handle_endtag(self, tag: str) -> None:
        if self._in_header and tag == "span":
            self._in_header = False
            text = _collapse_text(self._header_chunks)
            match = re.match(r"Replays Created by\s+(.+)$", text)
            if match:
                self.username = match.group(1).strip()
            else:
                empty = re.match(r"(.+?)\s+has no saved replays$", text)
                if empty:
                    self.username = empty.group(1).strip()
        if self._in_cell and tag == "div":
            self._in_cell = False
            self._cells.append(_collapse_text(self._cell_chunks))
            self._cell_chunks = []
        if self._in_row and tag == "span" and getattr(self, "_capture_level", False):
            self._level_name = _collapse_text(self._cell_chunks) or self._level_name
            self._capture_level = False
        if self._in_row and tag == "li":
            self._row_depth -= 1
            if self._row_depth <= 0:
                self._in_row = False
                if self._replay_id is None:
                    return
                level_name = self._level_name or (self._cells[0] if self._cells else "")
                rating = _as_float(self._cells[1]) if len(self._cells) > 1 else 0.0
                created = _parse_date(self._cells[2]) if len(self._cells) > 2 else None
                self.replays.append(
                    UserReplay(
                        id=self._replay_id,
                        level_name=level_name,
                        rating=rating,
                        created_at=created,
                        user_id=self.user_id,
                    )
                )

    def handle_data(self, data: str) -> None:
        if self._in_header:
            self._header_chunks.append(data)
        if self._in_cell:
            self._cell_chunks.append(data)


def parse_user_replays_html(html_text: str, user_id: int) -> UserReplayPage:
    """Parse `profile_replays.tjf` HTML into a UserReplayPage."""
    if not html_text or not html_text.strip():
        raise ParseError("Empty profile replays HTML", body_preview="")
    parser = _UserReplayHTMLParser(user_id)
    try:
        parser.feed(html_text)
        parser.close()
    except Exception as exc:
        raise ParseError(
            f"Failed to parse profile replays HTML: {exc}",
            body_preview=preview(html_text),
        ) from exc
    if "account is not active" in html_text.lower():
        raise NotFoundError(f"User id {user_id} is not active")
    if not parser.username:
        raise NotFoundError(f"No replay list found for user id {user_id}")
    return UserReplayPage(user_id=user_id, username=parser.username, replays=tuple(parser.replays))


class _ProfileLevelHTMLParser(HTMLParser):
    def __init__(self, user_id: int) -> None:
        super().__init__(convert_charrefs=True)
        self.user_id = user_id
        self.username = ""
        self.kind = ""
        self.levels: list[ProfileLevel] = []
        self._in_header = False
        self._header_chunks: list[str] = []
        self._in_row = False
        self._row_depth = 0
        self._cells: list[str] = []
        self._cell_chunks: list[str] = []
        self._in_cell = False
        self._level_id: int | None = None
        self._level_name = ""
        self._capture_name = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key: (value or "") for key, value in attrs}
        classes = attrs_dict.get("class", "").split()
        if tag == "span" and "profile_pink" in classes:
            self._in_header = True
            self._header_chunks = []
        if tag == "li" and "white_li" in classes:
            self._in_row = True
            self._row_depth = 1
            self._cells = []
            self._level_id = None
            self._level_name = ""
            return
        if self._in_row and tag == "li":
            self._row_depth += 1
        if self._in_row and tag == "div" and "center_text" in classes:
            self._in_cell = True
            self._cell_chunks = []
        if self._in_row and tag == "span" and "profile_list" in classes:
            self._capture_name = True
        if self._in_row and tag == "a":
            match = re.search(r"level_id=(\d+)", attrs_dict.get("href", ""))
            if match:
                self._level_id = int(match.group(1))

    def handle_endtag(self, tag: str) -> None:
        if self._in_header and tag == "span":
            self._in_header = False
            text = _collapse_text(self._header_chunks)
            created = re.match(r"Levels created by\s+(.+)$", text)
            favorites = re.match(r"(.+?)'s favorite levels$", text)
            empty_created = re.match(r"(.+?)\s+has no published levels$", text)
            empty_favorites = re.match(r"(.+?)\s+has no favorite levels$", text)
            if created:
                self.username = created.group(1).strip()
                self.kind = "created"
            elif favorites:
                self.username = favorites.group(1).strip()
                self.kind = "favorites"
            elif empty_created:
                self.username = empty_created.group(1).strip()
                self.kind = "created"
            elif empty_favorites:
                self.username = empty_favorites.group(1).strip()
                self.kind = "favorites"
        if self._in_cell and tag == "div":
            self._in_cell = False
            self._cells.append(_collapse_text(self._cell_chunks))
            self._cell_chunks = []
        if self._in_row and tag == "span" and self._capture_name:
            self._level_name = _collapse_text(self._cell_chunks) or self._level_name
            self._capture_name = False
        if self._in_row and tag == "li":
            self._row_depth -= 1
            if self._row_depth <= 0:
                self._in_row = False
                if self._level_id is None:
                    return
                name = self._level_name or (self._cells[0] if self._cells else "")
                rating = _as_float(self._cells[1]) if len(self._cells) > 1 else 0.0
                created = _parse_date(self._cells[2]) if len(self._cells) > 2 else None
                self.levels.append(
                    ProfileLevel(
                        id=self._level_id,
                        name=name,
                        rating=rating,
                        created_at=created,
                        user_id=self.user_id,
                    )
                )

    def handle_data(self, data: str) -> None:
        if self._in_header:
            self._header_chunks.append(data)
        if self._in_cell:
            self._cell_chunks.append(data)


def parse_profile_levels_html(
    html_text: str,
    user_id: int,
    *,
    kind: str,
) -> ProfileLevelPage:
    """Parse `profile_levels.tjf` or `profile_favs.tjf` HTML."""
    if not html_text or not html_text.strip():
        raise ParseError("Empty profile level list HTML", body_preview="")
    if "account is not active" in html_text.lower():
        raise NotFoundError(f"User id {user_id} is not active")
    parser = _ProfileLevelHTMLParser(user_id)
    try:
        parser.feed(html_text)
        parser.close()
    except Exception as exc:
        raise ParseError(
            f"Failed to parse profile level list HTML: {exc}",
            body_preview=preview(html_text),
        ) from exc
    if not parser.username or parser.kind != kind:
        raise NotFoundError(f"No {kind} level list found for user id {user_id}")
    return ProfileLevelPage(
        user_id=user_id,
        username=parser.username,
        levels=tuple(parser.levels),
        kind=kind,
    )
