"""Instagram handles and hashtags on clubs, teams, tournaments and leagues (SB-2037).

The same rules as the database check constraints in
supabase/migrations/20261206120000_instagram_tags.sql:

- handle: up to 30 characters, stored without the @, letters, digits, '.'
  and '_' (the rules of ``user_profiles.instagram_handle``).
- hashtags: stored without the #, letters, digits and '_', no duplicates
  compared case-insensitively.

Input is forgiving about the decoration people type (a leading @ or #,
surrounding spaces, a comma-separated string) and strict about the rest.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, field_validator

HANDLE_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")
HASHTAG_RE = re.compile(r"^[A-Za-z0-9_]{1,100}$")
# Per entity. A caption takes up to 30 (Meta's IG Graph API reference,
# ig-user/media `caption`); one club needs nowhere near that.
MAX_HASHTAGS_PER_ENTITY = 10


def normalize_handle(value: Any) -> str | None:
    """'@ifa.academy ' -> 'ifa.academy'; '' or None -> None (cleared)."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Instagram handle must be text")
    handle = value.strip().removeprefix("@").strip()
    if not handle:
        return None
    if not HANDLE_RE.match(handle):
        raise ValueError("Instagram handle: up to 30 letters, digits, '.' or '_', without the @")
    return handle


def normalize_hashtags(value: Any, limit: int = MAX_HASHTAGS_PER_ENTITY) -> list[str] | None:
    """A list, or a string split on commas and spaces, without the #.

    Duplicates are dropped case-insensitively, keeping the first spelling.
    None stays None; an empty list or blank string is [] (cleared).
    """
    if value is None:
        return None
    if isinstance(value, str):
        items = re.split(r"[,\s]+", value)
    elif isinstance(value, list | tuple):
        items = list(value)
    else:
        raise ValueError("Hashtags must be a list or a comma-separated string")

    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            raise ValueError("Each hashtag must be text")
        tag = item.strip().lstrip("#").strip()
        if not tag:
            continue
        if not HASHTAG_RE.match(tag):
            raise ValueError(f"Hashtag {item.strip()!r}: letters, digits or '_' only, without the #")
        if tag.lower() in seen:
            continue
        seen.add(tag.lower())
        out.append(tag)
    if len(out) > limit:
        raise ValueError(f"At most {limit} hashtags")
    return out


class InstagramTagsUpdate(BaseModel):
    """PATCH body for an entity's Instagram fields (admin only).

    A field left out is left alone; a field sent as null or empty clears it.
    """

    instagram_handle: str | None = None
    instagram_hashtags: list[str] | None = None

    @field_validator("instagram_handle", mode="before")
    @classmethod
    def _handle(cls, v: Any) -> str | None:
        return normalize_handle(v)

    @field_validator("instagram_hashtags", mode="before")
    @classmethod
    def _hashtags(cls, v: Any) -> list[str] | None:
        return normalize_hashtags(v)

    def changes(self) -> dict[str, Any]:
        """Only the fields the caller sent, ready for the database."""
        return {k: getattr(self, k) for k in self.model_fields_set}
