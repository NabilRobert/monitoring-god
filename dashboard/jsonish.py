"""Narrowing parsed JSON (typed Any) to the shapes the code reads, so a
missing or odd field becomes empty instead of an exception."""

from typing import Any, cast


def obj(value: object) -> dict[str, Any]:
    """`value` if it's a JSON object, else {}."""
    return cast(dict[str, Any], value) if isinstance(value, dict) else {}


def arr(value: object) -> list[Any]:
    """`value` if it's a JSON array, else []."""
    return cast(list[Any], value) if isinstance(value, list) else []


def str_map(value: object, limit: int = 2000) -> dict[str, str]:
    """A JSON object of labels or annotations, every value as a capped string."""
    return {str(k)[:100]: str(v)[:limit] for k, v in obj(value).items()}
