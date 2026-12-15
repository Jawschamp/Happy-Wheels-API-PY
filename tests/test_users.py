"""UsersAPI tests."""

from __future__ import annotations

import pytest
import responses

from happywheels import ValidationError

LEVEL_URL = "https://totaljerkface.com/get_level.hw"
PROFILE_URL = "https://totaljerkface.com/profile.tjf"


def test_users_search_returns_unique_authors(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.POST, LEVEL_URL, body=fixture_text("search_by_name_test.xml"), status=200
    )
    result = client.users.search("MKPlatinumRare")
    assert "action=search_by_user" in mocked_responses.calls[0].request.body
    assert len(result.users) >= 1
    assert result.users[0].username == "MKPlatinumRare"
    assert len(result.levels) >= 1
    assert list(result)[0].username == "MKPlatinumRare"


def test_users_get_profile(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.GET,
        PROFILE_URL,
        body=fixture_text("profile_2.html"),
        status=200,
    )
    profile = client.users.get(2)
    assert profile.username == "Jim Bonacci"
    assert profile.id == 2
    assert mocked_responses.calls[0].request.url.endswith("uid=2")


def test_users_levels_payload(mocked_responses, fixture_text, client):
    mocked_responses.add(
        responses.POST, LEVEL_URL, body=fixture_text("search_by_name_test.xml"), status=200
    )
    page = client.users.levels(11156561, sort_by="newest", uploaded="anytime")
    body = mocked_responses.calls[0].request.body
    assert "action=get_pub_by_user" in body
    assert "user_id=11156561" in body
    assert len(page) >= 1


def test_users_get_validation(client):
    with pytest.raises(ValidationError):
        client.users.get(0)
