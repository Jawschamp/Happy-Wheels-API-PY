"""HTML/XML helpers that are not model construction."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any

from .exceptions import NotFoundError, ParseError, preview
from .models import UserProfile, _parse_date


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
