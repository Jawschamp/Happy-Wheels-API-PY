"""Replay listing, metadata, and binary download operations."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import TYPE_CHECKING

from .constants import PROFILE_REPLAYS_PATH, REPLAY_ENDPOINT, ReplaySortBy
from .exceptions import NotFoundError, ParseError, preview
from .http import raise_api_failure
from .models import (
    Replay,
    ReplayDownload,
    ReplayPage,
    UserReplayPage,
    parse_combined_replay,
    parse_replay_page,
)
from .parsing import parse_user_replays_html
from .validate import enum_value, require_positive_int

if TYPE_CHECKING:
    from .http import HttpClient


class ReplaysAPI:
    """Replay operations backed by `replay.hw` and profile replay HTML."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def for_level(
        self,
        level_id: int | str,
        *,
        sort_by: ReplaySortBy | str = ReplaySortBy.COMPLETION_TIME,
        page: int = 1,
    ) -> ReplayPage:
        """List replays for a level via ``action=get_all_by_level``.

        The game client sends ``level_id``, ``page``, and ``sortby`` in
        ``newest|oldest|rating|completion_time``. ``page`` is a 1-based set
        index; the Flash browser loads 500 replays per set.

        This action was POSTed live from the probe environment and returned a
        Cloudflare challenge, including when the official game page requested
        it. The method follows that request shape. Successful XML is parsed
        from the ``<rp>`` records the game reads.
        """
        lid = require_positive_int(level_id, "level_id")
        page_n = require_positive_int(page, "page")
        parsed = self._http.post_xml(
            REPLAY_ENDPOINT,
            {
                "action": "get_all_by_level",
                "level_id": lid,
                "page": page_n,
                "sortby": enum_value(sort_by, ReplaySortBy),
            },
        )
        if not parsed:
            return ReplayPage(replays=(), page=page_n, level_id=lid, raw={})
        return parse_replay_page(parsed, page=page_n, level_id=lid)

    def get(self, replay_id: int | str) -> Replay:
        """Fetch replay metadata and its level via ``action=get_combined``.

        The returned replay includes the ``uc`` comment text. Like the list
        action, live ``replay.hw`` bodies were Cloudflare challenges here.
        Raises :class:`NotFoundError` when the response has no replay record.
        """
        rid = require_positive_int(replay_id, "replay_id")
        parsed = self._http.post_xml(
            REPLAY_ENDPOINT,
            {"action": "get_combined", "replay_id": rid},
        )
        if not parsed:
            raise NotFoundError(f"Replay {rid} not found (empty API response)")
        try:
            replay = parse_combined_replay(parsed)
        except ValueError as exc:
            raise NotFoundError(f"Replay {rid} not found") from exc
        if replay.id == 0:
            raise NotFoundError(f"Replay {rid} not found")
        return replay

    def download(
        self,
        replay_id: int | str,
        *,
        level_id: int | str | None = None,
        path: str | Path | None = None,
    ) -> ReplayDownload:
        """Download a replay recording via ``action=get_cmb_records``.

        ``level_id`` is required by the game client. When it is omitted, this
        method looks the replay up with ``get_combined`` first. Pass
        ``level_id`` when that lookup is unavailable.

        The response is binary: a big-endian int32 length, the recording, then
        the encrypted level record. ``path``, when given, writes the recording
        bytes. The level record is returned undecrypted.
        """
        rid = require_positive_int(replay_id, "replay_id")
        if level_id is None:
            replay = self.get(rid)
            if replay.level_id is None:
                raise NotFoundError(f"Replay {rid} did not include a level id")
            lid = replay.level_id
        else:
            lid = require_positive_int(level_id, "level_id")

        body = self._http.post_bytes(
            REPLAY_ENDPOINT,
            {"action": "get_cmb_records", "replay_id": rid, "level_id": lid},
        )
        download = _split_replay_records(body, replay_id=rid, level_id=lid)
        if path is not None:
            download.save(path)
        return download

    def for_user(self, user_id: int | str) -> UserReplayPage:
        """List a user's public replays from ``profile_replays.tjf``.

        Live-verified: ``GET /profile_replays.tjf?uid=2`` returned HTML rows
        with level name, rating, created date, and ``replay_id`` watch links.
        The captured page listed every replay and did not include pagination.
        """
        uid = require_positive_int(user_id, "user_id")
        html = self._http.get_text(PROFILE_REPLAYS_PATH, params={"uid": uid})
        return parse_user_replays_html(html, uid)


def _split_replay_records(body: bytes, *, replay_id: int, level_id: int) -> ReplayDownload:
    if not body:
        raise NotFoundError(f"Replay {replay_id} download returned an empty body")
    prefix = body[:32].decode("utf-8", errors="replace").lstrip()
    if prefix.lower().startswith("failure"):
        raise_api_failure(prefix)
    if len(body) < 4:
        raise ParseError(
            "Replay download was shorter than the recording length prefix",
            body_preview=preview(prefix),
        )
    (length,) = struct.unpack(">i", body[:4])
    if length < 0 or 4 + length > len(body):
        raise ParseError(
            f"Replay download length prefix {length} does not fit the response",
            body_preview=preview(prefix),
        )
    recording = body[4 : 4 + length]
    level_record = body[4 + length :]
    if not recording:
        raise ParseError(
            "Replay download contained an empty recording",
            body_preview=preview(prefix),
        )
    return ReplayDownload(
        replay_id=replay_id,
        level_id=level_id,
        recording=recording,
        level_record=level_record,
        raw=body,
    )
