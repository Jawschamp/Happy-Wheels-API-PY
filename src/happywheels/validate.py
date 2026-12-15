"""Shared input validation helpers."""

from __future__ import annotations

from enum import Enum
from typing import TypeVar

from .exceptions import ValidationError

E = TypeVar("E", bound=Enum)


def enum_value(value: E | str, enum_cls: type[E]) -> str:
    if isinstance(value, enum_cls):
        return value.value  # type: ignore[return-value]
    text = str(value).strip().lower()
    allowed = {item.value for item in enum_cls}
    if text not in allowed:
        raise ValidationError(
            f"Invalid {enum_cls.__name__} value {value!r}; expected one of {sorted(allowed)}"
        )
    return text


def require_nonempty_string(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")
    return value.strip()


def require_positive_int(value: int | str, name: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{name} must be an integer") from exc
    if number < 1:
        raise ValidationError(f"{name} must be >= 1")
    return number
