"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest
import responses

from happywheels import HappyWheels

FIXTURES = Path(__file__).parent / "fixtures"
BASE = "https://totaljerkface.com"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def fixture_text(fixtures_dir: Path):
    def _load(name: str) -> str:
        return (fixtures_dir / name).read_text(encoding="utf-8")

    return _load


@pytest.fixture
def mocked_responses():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps


@pytest.fixture
def client() -> HappyWheels:
    return HappyWheels(cache=False, max_retries=0, timeout=5)
