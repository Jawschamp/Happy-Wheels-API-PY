"""Shared HTTP transport with timeouts, retries, and error mapping."""

from __future__ import annotations

import random
import time
from typing import Any, Mapping
from urllib.parse import urljoin

import requests
import xmltodict

from .cache import TTLCache
from .exceptions import (
    HTTPError,
    ParseError,
    RateLimitError,
    preview,
)


class HttpClient:
    """Single shared request layer used by all API namespaces."""

    def __init__(
        self,
        *,
        base_url: str = "https://totaljerkface.com",
        timeout: float = 20.0,
        max_retries: int = 3,
        backoff_factor: float = 0.6,
        user_agent: str = "happywheels-python/0.1 (+https://github.com/)",
        session: requests.Session | None = None,
        cache: TTLCache | None = None,
        cache_post: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.cache = cache
        self.cache_post = cache_post
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", user_agent)
        self.session.headers.setdefault("Accept", "*/*")

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def build_url(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        return urljoin(self.base_url + "/", path.lstrip("/"))

    def request_text(
        self,
        method: str,
        path: str,
        *,
        data: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
        use_cache: bool = True,
    ) -> str:
        """Perform an HTTP request and return the response body as text."""
        url = self.build_url(path)
        method_u = method.upper()
        payload = _normalize_mapping(data)
        query = _normalize_mapping(params)
        cache_key = None
        if use_cache and self.cache is not None and (
            method_u == "GET" or (method_u == "POST" and self.cache_post)
        ):
            cache_key = (method_u, url, tuple(sorted(query.items())), tuple(sorted(payload.items())))
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self.session.request(
                    method_u,
                    url,
                    data=payload or None,
                    params=query or None,
                    timeout=self.timeout,
                )
            except requests.Timeout as exc:
                last_error = HTTPError(
                    f"Request timed out after {self.timeout}s ({method_u} {url})",
                    url=url,
                )
                if attempt >= self.max_retries:
                    raise last_error from exc
                self._sleep(attempt)
                continue
            except requests.RequestException as exc:
                last_error = HTTPError(f"Request failed: {exc}", url=url)
                if attempt >= self.max_retries:
                    raise last_error from exc
                self._sleep(attempt)
                continue

            body = response.text or ""
            status = response.status_code

            if status == 403 and _looks_like_cloudflare(body):
                last_error = RateLimitError(
                    "Cloudflare challenge/block while calling Happy Wheels API; "
                    "retry later or reduce request rate.",
                    status_code=status,
                    url=str(response.url),
                    body_preview=preview(body),
                )
                if attempt >= self.max_retries:
                    raise last_error
                self._sleep(attempt, jitter=True)
                continue

            if status >= 500:
                last_error = HTTPError(
                    f"Server error HTTP {status} for {method_u} {url}",
                    status_code=status,
                    url=str(response.url),
                    body_preview=preview(body),
                )
                if attempt >= self.max_retries:
                    raise last_error
                self._sleep(attempt)
                continue

            if status == 429:
                last_error = RateLimitError(
                    f"Rate limited (HTTP 429) for {method_u} {url}",
                    status_code=status,
                    url=str(response.url),
                    body_preview=preview(body),
                )
                if attempt >= self.max_retries:
                    raise last_error
                self._sleep(attempt, jitter=True)
                continue

            if status >= 400:
                raise HTTPError(
                    f"HTTP {status} for {method_u} {url}",
                    status_code=status,
                    url=str(response.url),
                    body_preview=preview(body),
                )

            # Soft throttle pattern observed live: HTTP 200 + empty body under load.
            if status == 200 and body == "" and method_u == "POST" and payload:
                last_error = RateLimitError(
                    "Empty HTTP 200 response from get_level.hw (possible soft rate limit). "
                    "Retrying with backoff.",
                    status_code=status,
                    url=str(response.url),
                    body_preview="",
                )
                if attempt >= self.max_retries:
                    # Return empty string; callers treat as empty result set.
                    break
                self._sleep(attempt, jitter=True)
                continue

            if cache_key is not None and self.cache is not None and body:
                self.cache.set(cache_key, body)
            return body

        if last_error is not None and body == "":
            return ""
        if last_error is not None:
            raise last_error
        return ""

    def post_xml(self, path: str, data: Mapping[str, Any], *, use_cache: bool = True) -> dict[str, Any]:
        """POST form data and parse an XML body into a dict."""
        text = self.request_text("POST", path, data=data, use_cache=use_cache)
        if not text.strip():
            return {}
        stripped = text.lstrip()
        if stripped.lower().startswith("failure"):
            raise_api_failure(stripped)
        if _looks_like_cloudflare(text) or stripped.lower().startswith("<!doctype html"):
            raise RateLimitError(
                "Received HTML/Cloudflare body instead of XML from the Happy Wheels API.",
                body_preview=preview(text),
            )
        try:
            parsed = xmltodict.parse(text)
        except Exception as exc:  # noqa: BLE001 - xmltodict raises assorted parse errors
            raise ParseError(
                f"Failed to parse XML response: {exc}",
                body_preview=preview(text),
            ) from exc
        if not isinstance(parsed, dict):
            raise ParseError("XML root did not parse to a dictionary", body_preview=preview(text))
        return parsed

    def get_text(self, path: str, *, params: Mapping[str, Any] | None = None, use_cache: bool = True) -> str:
        return self.request_text("GET", path, params=params, use_cache=use_cache)

    def request_bytes(
        self,
        method: str,
        path: str,
        *,
        data: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> bytes:
        """Perform an HTTP request and return the raw response body.

        Binary replay downloads cannot use :meth:`request_text`, because
        ``response.text`` would corrupt the recording bytes. Bodies are not
        cached.
        """
        url = self.build_url(path)
        method_u = method.upper()
        payload = _normalize_mapping(data)
        query = _normalize_mapping(params)

        last_error: Exception | None = None
        body = b""
        for attempt in range(self.max_retries + 1):
            try:
                response = self.session.request(
                    method_u,
                    url,
                    data=payload or None,
                    params=query or None,
                    timeout=self.timeout,
                )
            except requests.Timeout as exc:
                last_error = HTTPError(
                    f"Request timed out after {self.timeout}s ({method_u} {url})",
                    url=url,
                )
                if attempt >= self.max_retries:
                    raise last_error from exc
                self._sleep(attempt)
                continue
            except requests.RequestException as exc:
                last_error = HTTPError(f"Request failed: {exc}", url=url)
                if attempt >= self.max_retries:
                    raise last_error from exc
                self._sleep(attempt)
                continue

            body = response.content or b""
            status = response.status_code
            preview_text = _decode_preview(body)

            if status == 403 and _looks_like_cloudflare(preview_text):
                last_error = RateLimitError(
                    "Cloudflare challenge/block while calling Happy Wheels API; "
                    "retry later or reduce request rate.",
                    status_code=status,
                    url=str(response.url),
                    body_preview=preview(preview_text),
                )
                if attempt >= self.max_retries:
                    raise last_error
                self._sleep(attempt, jitter=True)
                continue

            if status >= 500:
                last_error = HTTPError(
                    f"Server error HTTP {status} for {method_u} {url}",
                    status_code=status,
                    url=str(response.url),
                    body_preview=preview(preview_text),
                )
                if attempt >= self.max_retries:
                    raise last_error
                self._sleep(attempt)
                continue

            if status == 429:
                last_error = RateLimitError(
                    f"Rate limited (HTTP 429) for {method_u} {url}",
                    status_code=status,
                    url=str(response.url),
                    body_preview=preview(preview_text),
                )
                if attempt >= self.max_retries:
                    raise last_error
                self._sleep(attempt, jitter=True)
                continue

            if status >= 400:
                raise HTTPError(
                    f"HTTP {status} for {method_u} {url}",
                    status_code=status,
                    url=str(response.url),
                    body_preview=preview(preview_text),
                )

            if status == 200 and body == b"" and method_u == "POST" and payload:
                last_error = RateLimitError(
                    "Empty HTTP 200 response from the Happy Wheels API "
                    "(possible soft rate limit). Retrying with backoff.",
                    status_code=status,
                    url=str(response.url),
                    body_preview="",
                )
                if attempt >= self.max_retries:
                    break
                self._sleep(attempt, jitter=True)
                continue

            if _looks_like_cloudflare(preview_text) or preview_text.lstrip().lower().startswith(
                "<!doctype html"
            ):
                raise RateLimitError(
                    "Received HTML/Cloudflare body instead of replay data from the Happy Wheels API.",
                    status_code=status,
                    url=str(response.url),
                    body_preview=preview(preview_text),
                )
            return body

        if last_error is not None and body == b"":
            return b""
        if last_error is not None:
            raise last_error
        return b""

    def post_bytes(self, path: str, data: Mapping[str, Any]) -> bytes:
        """POST form data and return the raw response body."""
        return self.request_bytes("POST", path, data=data)

    def _sleep(self, attempt: int, *, jitter: bool = False) -> None:
        delay = self.backoff_factor * (2**attempt)
        if jitter:
            delay += random.uniform(0, self.backoff_factor)
        time.sleep(delay)


def _normalize_mapping(data: Mapping[str, Any] | None) -> dict[str, str]:
    if not data:
        return {}
    out: dict[str, str] = {}
    for key, value in data.items():
        if value is None:
            continue
        out[str(key)] = str(value)
    return out


def _looks_like_cloudflare(body: str) -> bool:
    lowered = body.lower()
    return "just a moment" in lowered or "cf-browser-verification" in lowered or "cloudflare" in lowered and "challenge" in lowered


def _decode_preview(body: bytes, limit: int = 400) -> str:
    return body[:limit].decode("utf-8", errors="replace")


def raise_api_failure(body: str) -> None:
    """Raise when the game API returns a ``failure:<code>`` body."""
    text = body.strip()
    code = text.split(":", 1)[1].strip() if ":" in text else text
    raise HTTPError(
        f"Happy Wheels API failure: {code or 'unknown'}",
        body_preview=preview(text),
    )
