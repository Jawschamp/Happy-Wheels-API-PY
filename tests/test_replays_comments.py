"""Replay, news, and comment tests using live HTML fixtures and protocol samples."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest
import responses

from happywheels import HTTPError, NotFoundError, ParseError, ValidationError
from happywheels.constants import ReplaySortBy

REPLAY_URL = "https://totaljerkface.com/replay.hw"
NEWS_URL = "https://totaljerkface.com/news.tjf"
COMMENTS_URL = "https://totaljerkface.com/news_comments.tjf"
PROFILE_REPLAYS_URL = "https://totaljerkface.com/profile_replays.tjf"


def test_user_replays_from_profile_html(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.GET,
        PROFILE_REPLAYS_URL,
        body=fixture_text("profile_replays_2.html"),
        status=200,
    )
    page = client.users.replays(2)
    assert page.username == "Jim Bonacci"
    assert len(page) == 3
    assert page[0].id == 69982364
    assert page[0].level_name == "Harpoon Survival 1"
    assert page[0].rating == 2.5
    assert page[0].created_at == date(2026, 12, 11)
    assert page[0].url.endswith("replay_id=69982364")
    assert "uid=2" in mocked_responses.calls[0].request.url
    assert client.replays.for_user(2)[1].id == 69494543


def test_news_list_and_second_page(mocked_responses, fixture_text, client):
    mocked_responses.add(responses.GET, NEWS_URL, body=fixture_text("news_page1.html"), status=200)
    mocked_responses.add(responses.GET, NEWS_URL, body=fixture_text("news_page2.html"), status=200)

    first = client.news.list()
    assert first.page == 1
    assert first.total_pages == 12
    assert first[0].id == 92
    assert first[0].title == "Happy Wheels on Steam"
    assert first[0].author == "Jim"
    assert first[0].published_at == date(2026, 9, 21)
    assert first[0].comment_count == 221
    assert "Happy Wheels is releasing on Steam" in first[0].body
    assert "pg=" not in mocked_responses.calls[0].request.url

    second = client.news.list(page=2)
    assert second[0].title == "Minor Happy Wheels Update"
    assert "harpoon gun" in second[0].body
    assert "pg=1" in mocked_responses.calls[1].request.url


def test_news_comments_page(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.GET,
        COMMENTS_URL,
        body=fixture_text("news_comments_92.html"),
        status=200,
    )
    page = client.comments.for_news(92)
    assert page.page == 1
    assert page.total_pages == 4
    assert page.post is not None
    assert page.post.title == "Happy Wheels on Steam"
    assert len(page) == 3
    assert page[0].author.username == "supriestkid26"
    assert page[0].author.id == 10983985
    assert page[0].posted_at == date(2026, 12, 16)
    assert page[2].body.startswith("i won't buy it")
    assert "nid=92" in mocked_responses.calls[0].request.url


def test_download_all_news_comments(mocked_responses, fixture_text, client, tmp_path: Path):
    mocked_responses.add(
        responses.GET,
        COMMENTS_URL,
        body=fixture_text("news_comments_92.html"),
        status=200,
    )
    mocked_responses.add(
        responses.GET,
        COMMENTS_URL,
        body=fixture_text("news_comments_92_page2.html"),
        status=200,
    )
    # The trimmed fixtures advertise 4 pages. Serve page 2 for the remaining pages too.
    mocked_responses.add(
        responses.GET,
        COMMENTS_URL,
        body=fixture_text("news_comments_92_page2.html"),
        status=200,
    )
    mocked_responses.add(
        responses.GET,
        COMMENTS_URL,
        body=fixture_text("news_comments_92_page2.html"),
        status=200,
    )
    out = tmp_path / "comments.json"
    comments = client.comments.download(92, out)
    assert len(comments) == 3 + 2 + 2 + 2
    assert comments[3].author.username == "goldengamer2015"
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["news_id"] == 92
    assert saved["title"] == "Happy Wheels on Steam"
    assert saved["comments"][0]["author"] == "supriestkid26"
    urls = [call.request.url for call in mocked_responses.calls]
    assert any("pg=1" in url for url in urls)
    assert any("pg=3" in url for url in urls)


def test_replay_list_and_lookup(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.POST,
        REPLAY_URL,
        body=fixture_text("replay_list_schema_sample.xml"),
        status=200,
    )
    mocked_responses.add(
        responses.POST,
        REPLAY_URL,
        body=fixture_text("replay_combined_schema_sample.xml"),
        status=200,
    )
    page = client.replays.for_level(22, sort_by=ReplaySortBy.NEWEST)
    assert "action=get_all_by_level" in mocked_responses.calls[0].request.body
    assert "sortby=newest" in mocked_responses.calls[0].request.body
    assert "level_id=22" in mocked_responses.calls[0].request.body
    assert len(page) == 2
    assert page[0].comment == "clean finish"
    assert page[0].completed is True
    assert page[0].completion_seconds == 30.5
    assert page[0].created_at == datetime(2026, 12, 11, 8, 15, 30)
    assert page[1].completed is False
    assert page[1].comment is None

    replay = client.replays.get(11)
    assert "action=get_combined" in mocked_responses.calls[1].request.body
    assert replay.level is not None
    assert replay.level.name == "Sample Level"
    assert replay.level_id == 22
    assert replay.comment == "clean finish"
    assert replay.architecture == "win"


def test_replay_download_splits_and_saves(mocked_responses, fixtures_dir, client, tmp_path: Path):
    payload = (fixtures_dir / "replay_records_schema_sample.bin").read_bytes()
    mocked_responses.add(responses.POST, REPLAY_URL, body=payload, status=200)
    out = tmp_path / "run.replay"
    download = client.replays.download(11, level_id=22, path=out)
    assert download.recording == b"REPLAY-RECORDING"
    assert download.level_record == b"ENCRYPTED-LEVEL-RECORD"
    assert out.read_bytes() == b"REPLAY-RECORDING"
    body = mocked_responses.calls[0].request.body
    assert "action=get_cmb_records" in body
    assert "replay_id=11" in body
    assert "level_id=22" in body


def test_replay_download_looks_up_level_id(mocked_responses, fixture_text, fixtures_dir, client):
    mocked_responses.add(
        responses.POST,
        REPLAY_URL,
        body=fixture_text("replay_combined_schema_sample.xml"),
        status=200,
    )
    mocked_responses.add(
        responses.POST,
        REPLAY_URL,
        body=(fixtures_dir / "replay_records_schema_sample.bin").read_bytes(),
        status=200,
    )
    download = client.replays.download(11)
    assert download.level_id == 22
    assert "action=get_combined" in mocked_responses.calls[0].request.body
    assert "level_id=22" in mocked_responses.calls[1].request.body


def test_replay_failure_body(mocked_responses, client):
    mocked_responses.add(responses.POST, REPLAY_URL, body="failure:bad_param", status=200)
    with pytest.raises(HTTPError, match="bad_param"):
        client.replays.get(11)


def test_replay_download_rejects_short_body(mocked_responses, client):
    mocked_responses.add(responses.POST, REPLAY_URL, body=b"\x00\x01", status=200)
    with pytest.raises(ParseError):
        client.replays.download(11, level_id=22)


def test_missing_replay_raises(mocked_responses, client):
    mocked_responses.add(responses.POST, REPLAY_URL, body="<combined_data></combined_data>", status=200)
    with pytest.raises(NotFoundError):
        client.replays.get(11)


def test_replay_and_comment_validation(client):
    with pytest.raises(ValidationError):
        client.replays.for_level(0)
    with pytest.raises(ValidationError):
        client.replays.for_level(1, sort_by="plays")
    with pytest.raises(ValidationError):
        client.comments.for_news(0)
    with pytest.raises(ValidationError):
        client.news.list(page=0)
