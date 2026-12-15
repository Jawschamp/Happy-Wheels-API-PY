"""HTTP layer behavior: retries, errors, caching."""

from __future__ import annotations

import pytest
import responses

from happywheels import HappyWheels, HTTPError, RateLimitError
from happywheels.cache import TTLCache
from happywheels.http import HttpClient

LEVEL_URL = "https://totaljerkface.com/get_level.hw"


def test_retries_on_500_then_succeeds(mocked_responses, fixture_text):
    body = fixture_text("search_by_name_test.xml")
    mocked_responses.add(responses.POST, LEVEL_URL, body="nope", status=500)
    mocked_responses.add(responses.POST, LEVEL_URL, body=body, status=200)

    client = HappyWheels(cache=False, max_retries=2, backoff_factor=0.01)
    page = client.levels.search("test")
    assert len(page) >= 1
    assert len(mocked_responses.calls) == 2


def test_cloudflare_raises_rate_limit(mocked_responses):
    html = "<html><title>Just a moment...</title><body>cloudflare challenge</body></html>"
    mocked_responses.add(responses.POST, LEVEL_URL, body=html, status=403)

    client = HappyWheels(cache=False, max_retries=0, backoff_factor=0.01)
    with pytest.raises(RateLimitError):
        client.levels.search("test")


def test_http_4xx_raises(mocked_responses):
    mocked_responses.add(responses.POST, LEVEL_URL, body="missing", status=404)
    client = HappyWheels(cache=False, max_retries=0)
    with pytest.raises(HTTPError) as exc:
        client.levels.search("test")
    assert exc.value.status_code == 404


def test_cache_avoids_second_network_call(mocked_responses, fixture_text):
    body = fixture_text("search_by_name_test.xml")
    mocked_responses.add(responses.POST, LEVEL_URL, body=body, status=200)

    cache = TTLCache(maxsize=16, ttl=60)
    client = HappyWheels(cache=cache, max_retries=0)
    first = client.levels.search("test")
    second = client.levels.search("test")
    assert first[0].id == second[0].id
    assert len(mocked_responses.calls) == 1


def test_https_base_url_default():
    http = HttpClient(cache=None)
    assert http.base_url.startswith("https://")
    assert http.build_url("/get_level.hw").startswith("https://")
