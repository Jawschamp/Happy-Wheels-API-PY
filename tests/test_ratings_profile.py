"""Displayed ratings and the remaining public profile lists."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
import responses
import xmltodict

from happywheels import NotFoundError, ValidationError
from happywheels.models import average_rating, parse_level_page
from happywheels.parsing import parse_user_replays_html

PROFILE_URL = "https://totaljerkface.com/profile.tjf"
LEVELS_URL = "https://totaljerkface.com/profile_levels.tjf"
FAVS_URL = "https://totaljerkface.com/profile_favs.tjf"
REPLAYS_URL = "https://totaljerkface.com/profile_replays.tjf"
NEWS_URL = "https://totaljerkface.com/news.tjf"


def test_average_rating_matches_game_formula(fixture_text):
    page = parse_level_page(xmltodict.parse(fixture_text("search_by_name_test.xml")))
    level = page[0]
    assert level.rating == 2.1428
    assert level.votes == 4
    expected = average_rating(2.1428, 4)
    assert level.average_rating == expected
    assert 0.0 <= level.average_rating <= 5.0
    assert average_rating(4.5, 0) == 0.0


def test_created_levels_and_favorites(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.GET, LEVELS_URL, body=fixture_text("profile_levels_2.html"), status=200
    )
    mocked_responses.add(
        responses.GET, FAVS_URL, body=fixture_text("profile_favs_2.html"), status=200
    )
    created = client.users.created_levels(2)
    assert created.username == "Jim Bonacci"
    assert created.kind == "created"
    assert created[0].id == 10010236
    assert created[0].name == "test"
    assert created[0].rating == 3.3735
    assert created[0].created_at == date(2018, 7, 20)
    assert "uid=2" in mocked_responses.calls[0].request.url

    favorites = client.users.favorites(2)
    assert favorites.username == "Jim Bonacci"
    assert favorites.kind == "favorites"
    assert favorites[0].name == "gut bus extreme"
    assert favorites[0].rating == 2.6875
    assert favorites[0].id == 1473715


def test_empty_and_inactive_replay_lists(fixture_text):
    empty = parse_user_replays_html(fixture_text("profile_replays_1_empty.html"), 1)
    assert empty.username == "Ben Haynes"
    assert len(empty) == 0
    with pytest.raises(NotFoundError):
        parse_user_replays_html(fixture_text("profile_replays_3_inactive.html"), 3)


def test_download_public_profile(mocked_responses, fixture_text, client, tmp_path: Path):
    mocked_responses.add(responses.GET, PROFILE_URL, body=fixture_text("profile_2.html"), status=200)
    mocked_responses.add(
        responses.GET, LEVELS_URL, body=fixture_text("profile_levels_2.html"), status=200
    )
    mocked_responses.add(
        responses.GET, REPLAYS_URL, body=fixture_text("profile_replays_2.html"), status=200
    )
    mocked_responses.add(
        responses.GET, FAVS_URL, body=fixture_text("profile_favs_2.html"), status=200
    )
    out = tmp_path / "jim.json"
    payload = client.users.download(2, out)
    assert payload["username"] == "Jim Bonacci"
    assert payload["created_levels"][0]["rating"] == 3.3735
    assert payload["replays"][0]["rating"] == 2.5
    assert payload["favorites"][0]["name"] == "gut bus extreme"
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["profile"]["location"] == "Brooklyn, NY"


def test_download_all_news(mocked_responses, fixture_text, client, tmp_path: Path):
    mocked_responses.add(responses.GET, NEWS_URL, body=fixture_text("news_page1.html"), status=200)
    for _ in range(11):
        mocked_responses.add(
            responses.GET, NEWS_URL, body=fixture_text("news_page2.html"), status=200
        )
    out = tmp_path / "news.json"
    posts = client.news.download(out)
    assert posts[0].id == 92
    assert len(posts) == 2 + 11 * 2
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved[0]["comment_count"] == 221
    assert "pg=11" in mocked_responses.calls[-1].request.url


def test_profile_list_validation(client):
    with pytest.raises(ValidationError):
        client.users.created_levels(0)
    with pytest.raises(ValidationError):
        client.users.favorites(-1)
    with pytest.raises(ValidationError):
        client.users.download(0)
