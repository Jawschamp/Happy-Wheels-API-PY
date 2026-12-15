"""Tests for XML/HTML model parsing using real observed shapes."""

from __future__ import annotations

import xmltodict

from happywheels.models import Level, parse_level_page
from happywheels.parsing import parse_profile_html


def test_parse_search_fixture(fixture_text):
    parsed = xmltodict.parse(fixture_text("search_by_name_test.xml"))
    page = parse_level_page(parsed)
    assert page.page == 1
    assert page.page_size == 500
    assert len(page) >= 1
    level = page[0]
    assert isinstance(level, Level)
    assert level.id == 11151523
    assert level.name == "test"
    assert level.author.username == "MKPlatinumRare"
    assert level.author.id == 11156561
    assert level.play_count == 382
    assert level.votes == 4
    assert level.description == "testing"
    assert "level_id=11151523" in level.url


def test_parse_get_all_plays_fixture(fixture_text):
    parsed = xmltodict.parse(fixture_text("get_all_plays_anytime.xml"))
    page = parse_level_page(parsed)
    assert len(page) >= 1
    top = page[0]
    assert top.name == "The Combine 2.1"
    assert top.play_count > 1_000_000
    assert top.character_id == 6


def test_parse_empty_lvs(fixture_text):
    parsed = xmltodict.parse(fixture_text("empty_lvs.xml"))
    page = parse_level_page(parsed)
    assert page.is_empty
    assert list(page) == []


def test_parse_profile_html(fixture_text):
    profile = parse_profile_html(fixture_text("profile_2.html"), user_id=2)
    assert profile.active is True
    assert profile.username == "Jim Bonacci"
    assert profile.website == "http://www.totaljerkface.com"
    assert profile.location == "Brooklyn, NY"
    assert profile.gender == "Male"
    assert profile.date_joined is not None
    assert profile.date_joined.year == 2009
