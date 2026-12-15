"""Exception hierarchy for the Happy Wheels client."""

from __future__ import annotations

from typing import Any


class HappyWheelsError(Exception):
    """Base error for all happywheels failures."""


class ValidationError(HappyWheelsError, ValueError):
    """Raised when caller input fails validation before a request is sent."""


class HTTPError(HappyWheelsError):
    """Raised when the HTTP layer fails or returns an unexpected status."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        url: str | None = None,
        body_preview: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.url = url
        self.body_preview = body_preview


class RateLimitError(HTTPError):
    """Raised when the server appears to be throttling or challenging requests."""


class NotFoundError(HappyWheelsError):
    """Raised when a requested resource is missing."""


class ParseError(HappyWheelsError):
    """Raised when a response body cannot be parsed as expected XML/HTML."""

    def __init__(self, message: str, *, body_preview: str | None = None) -> None:
        super().__init__(message)
        self.body_preview = body_preview


class AuthenticationError(HappyWheelsError):
    """Reserved for authenticated Totaljerkface operations (not used by public reads)."""


def preview(value: Any, limit: int = 240) -> str:
    """Return a short single-line preview of a response body."""
    text = "" if value is None else str(value)
    text = " ".join(text.split())
    if len(text) > limit:
        return text[: limit - 3] + "..."
    return text
