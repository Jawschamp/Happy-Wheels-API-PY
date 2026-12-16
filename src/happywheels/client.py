"""Top-level Happy Wheels client."""

from __future__ import annotations

from typing import Any

import requests

from .cache import TTLCache
from .comments import CommentsAPI
from .constants import DEFAULT_BASE_URL
from .http import HttpClient
from .levels import LevelsAPI
from .news import NewsAPI
from .replays import ReplaysAPI
from .users import UsersAPI


class HappyWheels:
    """High-level client for the Totaljerkface Happy Wheels level API.

    Example::

        from happywheels import HappyWheels

        hw = HappyWheels()
        levels = hw.levels.search("Impossible")
        users = hw.users.search("PlayerName")
        popular = hw.levels.popular()
        comments = hw.comments.for_news(92)
        replays = hw.users.replays(2)
        favorites = hw.users.favorites(2)
    """

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 20.0,
        max_retries: int = 3,
        backoff_factor: float = 0.6,
        user_agent: str | None = None,
        session: requests.Session | None = None,
        cache: bool | TTLCache = True,
        cache_ttl: float = 60.0,
        cache_maxsize: int = 256,
    ) -> None:
        """Create a client.

        Args:
            base_url: API origin. HTTPS is the default and is supported by the server.
            timeout: Per-request timeout in seconds.
            max_retries: Retries for timeouts, 5xx, 429, Cloudflare challenges,
                and empty soft-throttle bodies.
            backoff_factor: Base delay for exponential backoff.
            user_agent: Optional custom User-Agent string.
            session: Optional preconfigured ``requests.Session``.
            cache: ``True`` enables an in-memory TTL cache, ``False`` disables
                caching, or pass a :class:`TTLCache` instance.
            cache_ttl: TTL in seconds when ``cache=True``.
            cache_maxsize: Max entries when ``cache=True``.
        """
        ttl_cache: TTLCache | None
        if cache is True:
            ttl_cache = TTLCache(maxsize=cache_maxsize, ttl=cache_ttl)
        elif cache is False:
            ttl_cache = None
        else:
            ttl_cache = cache

        kwargs: dict[str, Any] = {
            "base_url": base_url,
            "timeout": timeout,
            "max_retries": max_retries,
            "backoff_factor": backoff_factor,
            "session": session,
            "cache": ttl_cache,
        }
        if user_agent is not None:
            kwargs["user_agent"] = user_agent

        self._http = HttpClient(**kwargs)
        self.levels = LevelsAPI(self._http)
        self.replays = ReplaysAPI(self._http)
        self.users = UsersAPI(self._http, self.levels, self.replays)
        self.news = NewsAPI(self._http)
        self.comments = CommentsAPI(self._http)

    @property
    def http(self) -> HttpClient:
        """Access the shared HTTP layer (advanced use)."""
        return self._http

    def clear_cache(self) -> None:
        """Clear the optional response cache."""
        if self._http.cache is not None:
            self._http.cache.clear()

    def close(self) -> None:
        """Close the underlying HTTP session."""
        self._http.close()

    def __enter__(self) -> HappyWheels:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
