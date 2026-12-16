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
from .models import (
    CommentPage,
    Level,
    LevelPage,
    NewsComment,
    NewsPage,
    NewsPost,
    ProfileLevel,
    ProfileLevelPage,
    Replay,
    ReplayDownload,
    ReplayPage,
    User,
    UserProfile,
    UserReplay,
    UserReplayPage,
)

__all__ = [
    "AuthenticationError",
    "CommentPage",
    "HTTPError",
    "HappyWheels",
    "HappyWheelsError",
    "Level",
    "LevelPage",
    "NewsComment",
    "NewsPage",
    "NewsPost",
    "NotFoundError",
    "ParseError",
    "ProfileLevel",
    "ProfileLevelPage",
    "RateLimitError",
    "Replay",
    "ReplayDownload",
    "ReplayPage",
    "User",
    "UserProfile",
    "UserReplay",
    "UserReplayPage",
    "ValidationError",
]

__version__ = "0.1.0"
