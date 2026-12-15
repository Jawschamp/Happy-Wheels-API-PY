"""LevelsAPI tests with mocked HTTP responses based on live fixtures."""

from __future__ import annotations

import pytest
import responses

from happywheels import HappyWheels, NotFoundError, ValidationError
from happywheels.constants import SortBy, Uploaded

BASE = "https://totaljerkface.com/get_level.hw"


def test_search_by_name(mocked_responses, fixture_text, client):
    body = fixture_text("search_by_name_test.xml")
    mocked_responses.add(responses.POST, BASE, body=body, status=200)

    page = client.levels.search("test", uploaded=Uploaded.ANYTIME, sort_by=SortBy.NEWEST)
    assert len(page) >= 1
    assert page[0].name == "test"

    assert len(mocked_responses.calls) == 1
    req = mocked_responses.calls[0].request
    assert "action=search_by_name" in req.body
    assert "sterm=test" in req.body
    assert "uploaded=anytime" in req.body
    assert "sortby=newest" in req.body


def test_search_by_user_action(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.POST, BASE, body=fixture_text("search_by_name_test.xml"), status=200
    )
    page = client.levels.search("MKPlatinumRare", by="user")
    assert "action=search_by_user" in mocked_responses.calls[0].request.body
    assert page[0].author.username == "MKPlatinumRare"


def test_popular_uses_get_all_plays(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.POST, BASE, body=fixture_text("get_all_plays_anytime.xml"), status=200
    )
    page = client.levels.popular()
    body = mocked_responses.calls[0].request.body
    assert "action=get_all" in body
    assert "sortby=plays" in body
    assert page[0].name == "The Combine 2.1"


def test_browse_sort_rating_payload(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.POST, BASE, body=fixture_text("search_sort_rating.xml"), status=200
    )
    page = client.levels.browse(sort_by="rating", uploaded="anytime")
    assert "sortby=rating" in mocked_responses.calls[0].request.body
    assert len(page) >= 1


def test_get_level_parses_lv_schema(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.POST,
        BASE,
        body=fixture_text("level_by_id_sample_from_search_schema.xml"),
        status=200,
    )
    level = client.levels.get(11151523)
    assert level.id == 11151523
    assert "action=get_level" in mocked_responses.calls[0].request.body
    assert "level_id=11151523" in mocked_responses.calls[0].request.body


def test_get_level_not_found_on_empty(mocked_responses, client):
    mocked_responses.add(responses.POST, BASE, body="", status=200)
    with pytest.raises(NotFoundError):
        client.levels.get(999)


def test_search_validation(client):
    with pytest.raises(ValidationError):
        client.levels.search("")
    with pytest.raises(ValidationError):
        client.levels.search("x", page=0)
    with pytest.raises(ValidationError):
        client.levels.search("x", sort_by="nope")


def test_empty_body_returns_empty_page(mocked_responses, client):
    mocked_responses.add(responses.POST, BASE, body="", status=200)
    # max_retries=0 on client fixture → empty page without raising after soft-throttle attempts
    hw = HappyWheels(cache=False, max_retries=0)
    page = hw.levels.search("test")
    assert page.is_empty
