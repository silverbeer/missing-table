"""Admin: Instagram handles and hashtags on clubs, teams, tournaments and leagues (SB-2037).

    GET   /api/admin/{kind}/{id}/instagram   the stored fields (+ for a team, its club's)
    PATCH /api/admin/{kind}/{id}/instagram   set either field; omitted = unchanged

`kind` is clubs, teams, tournaments or leagues. Leagues take hashtags only.

Admin only, because a wrong handle tags a stranger. Only the two Instagram
columns are ever written, so unlike PUT /api/clubs/{id} this cannot blank a
crest or colours.
"""

from __future__ import annotations

from typing import Any, Literal

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError

from auth import require_admin
from dao.base_dao import clear_cache
from models.instagram import InstagramTagsUpdate

logger = structlog.get_logger(__name__)
router = APIRouter(tags=["instagram"])

Kind = Literal["clubs", "teams", "tournaments", "leagues"]
HANDLE_KINDS = frozenset({"clubs", "teams", "tournaments"})
_MAX_ID = 2_147_483_647


def _columns(kind: str) -> str:
    base = "id, name, instagram_hashtags"
    if kind == "teams":
        return base + ", instagram_handle, club_id"
    return base + (", instagram_handle" if kind in HANDLE_KINDS else "")


def _client() -> Any:
    from app import club_dao

    return club_dao.client


def _read(client: Any, kind: str, entity_id: int) -> dict[str, Any] | None:
    rows = client.table(kind).select(_columns(kind)).eq("id", entity_id).limit(1).execute().data or []
    return rows[0] if rows else None


def _with_club(client: Any, row: dict[str, Any]) -> dict[str, Any]:
    """A team's view adds its club's fields, so admin sees what it falls back to."""
    club_id = row.get("club_id")
    club = _read(client, "clubs", club_id) if club_id else None
    return {
        **row,
        "club": ({k: club.get(k) for k in ("id", "name", "instagram_handle", "instagram_hashtags")} if club else None),
    }


def _check_id(entity_id: int) -> None:
    if entity_id < 1 or entity_id > _MAX_ID:
        raise HTTPException(status_code=404, detail="Not found")


@router.get("/api/admin/{kind}/{entity_id}/instagram")
async def get_instagram_tags(
    kind: Kind, entity_id: int, current_user: dict[str, Any] = Depends(require_admin)
) -> dict[str, Any]:
    _check_id(entity_id)
    client = _client()
    row = _read(client, kind, entity_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    return _with_club(client, row) if kind == "teams" else row


@router.patch("/api/admin/{kind}/{entity_id}/instagram")
async def set_instagram_tags(
    kind: Kind,
    entity_id: int,
    body: dict[str, Any],
    current_user: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """Set an entity's handle and/or hashtags. Null or empty clears a field."""
    _check_id(entity_id)
    try:
        update = InstagramTagsUpdate.model_validate(body)
    except ValidationError as e:
        first = e.errors()[0]
        raise HTTPException(
            status_code=422, detail=str(first.get("msg", "Invalid value")).removeprefix("Value error, ")
        ) from None
    changes = update.changes()
    if not changes:
        raise HTTPException(status_code=422, detail="Give instagram_handle, instagram_hashtags or both")
    if "instagram_handle" in changes and kind not in HANDLE_KINDS:
        raise HTTPException(status_code=422, detail="Leagues take hashtags only, not a handle")

    client = _client()
    if _read(client, kind, entity_id) is None:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        client.table(kind).update(changes).eq("id", entity_id).execute()
    except Exception as e:
        logger.error("instagram_tags.update_failed", kind=kind, entity_id=entity_id, error=str(e))
        raise HTTPException(status_code=500, detail="Could not save the Instagram fields") from None
    # Club, team, league and tournament reads are cached by their DAOs.
    clear_cache("mt:dao:*")
    logger.info(
        "instagram_tags.updated",
        kind=kind,
        entity_id=entity_id,
        fields=sorted(changes),
        admin=current_user.get("user_id"),
    )
    row = _read(client, kind, entity_id) or {}
    return _with_club(client, row) if kind == "teams" else row
