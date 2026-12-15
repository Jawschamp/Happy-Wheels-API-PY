"""Happy Wheels (Totaljerkface) API client."""

from .client import HappyWheels
from .exceptions import (
    AuthenticationError,
    HappyWheelsError,
    HTTPError,
    NotFoundError,
    ParseError,
    RateLimitError,
    ValidationError,
)
from .models import Level, LevelPage, User, UserProfile

__all__ = [
    "HappyWheels",
    "HappyWheelsError",
    "HTTPError",
    "NotFoundError",
    "ParseError",
    "RateLimitError",
    "ValidationError",
    "AuthenticationError",
    "Level",
    "LevelPage",
    "User",
    "UserProfile",
]

__version__ = "0.1.0"
