"""Tournament Match of the Day — one pick per tournament, day, age group and stage (SB-1559, SB-1750, SB-1927).

The tournament sibling of MotwDAO. A multi-day event like MLS NEXT Fest has
dozens of matches a day across six age groups, so the unit is (tournament,
day, age group) rather than the calendar week. A single-age tournament has
one slot a day, as it did before SB-1750.

SB-1927 adds the stage: a Fest day plays several competitions inside one age
group (Showcase, AD Cup, GA Cup Qualifier), and each gets its own pick. The
stage is the match's stage key from `match_stage_of` — the rule behind the
Stage chips — or '' for a match with no round, so a tournament without
stages keeps one slot a day per age group.

"Only one per slot" is the UNIQUE(tournament_id, match_date, age_group_id,
stage) constraint, not something this module remembers to check. Re-picking a slot
is an upsert on that key; past days stay as rows.

Reads never name the age_group_id column: a row without one takes its match's
age group, and the age filter runs here rather than in the query. That keeps
the public banner working on either side of the SB-1750 migration.

Match payloads come from `MatchDAO.get_match_by_id`, as in MotwDAO, so the
banner gets the same flattened shape (club colours, tournament name) the rest
of the frontend already knows.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import structlog

from dao.base_dao import MATCHES_READ_RELATION, BaseDAO
from dao.tournament_filters import match_stage_of

logger = structlog.get_logger()

TABLE = "tournament_match_of_the_day"
SLOT_CONFLICT = "tournament_id,match_date,age_group_id,stage"
# The stage of a match with no round: one slot, stored as '' so UNIQUE holds.
NO_STAGE = ""


def stage_of(match: dict[str, Any]) -> tuple[str, str | None]:
    """``(stage key, label)`` of a match: its slot's stage. ``(NO_STAGE, None)`` with no round.

    Pure: the same `match_stage_of` the Stage chips filter on, so a pick's
    stage and the chip a visitor taps always agree.
    """
    stage = match_stage_of(match.get("tournament_round"), match.get("tournament_group"))
    if stage is None:
        return NO_STAGE, None
    return stage.key, stage.label


# Concurrent match reads for a tournament's picks (SB-2286), bounded.
MATCH_READ_WORKERS = 8
# _hydrate's match argument when the caller has not read it yet.
_NOT_READ = object()


class MotdPickError(ValueError):
    """The match cannot be the pick for that tournament day.

    A ValueError so the endpoint turns it into a 400: the caller asked for
    something that cannot be true (a match from another tournament, on
    another day, in another age group, or with no age group at all), which is
    a bad request rather than a missing resource.
    """


class MotdWriteError(RuntimeError):
    """The pick was valid but could not be stored, or could not be cleared.

    Kept apart from "no such match" (None) and from "nothing was picked" (0) so
    the endpoint answers 5xx instead of a 404 that blames the match id or a 200
    that says the pick is gone. The cause is logged here, not carried in the
    message.
    """


def check_pick(
    match: dict[str, Any],
    tournament_id: int,
    match_date: str | None = None,
    age_group_id: int | None = None,
    stage: str | None = None,
) -> str:
    """Validate that `match` can be featured for `tournament_id`; return its date.

    Pure so the rule is testable without a database. `match_date`,
    `age_group_id` and `stage`, when the caller gives them, must agree with
    the match's own — picking for a day, an age group or a stage and passing
    a match from a different one is the mistake this catches.
    """
    if match.get("tournament_id") != tournament_id:
        raise MotdPickError(f"Match {match.get('id')} is not in tournament {tournament_id}")
    own_date = str(match.get("match_date") or "")[:10]
    if not own_date:
        raise MotdPickError(f"Match {match.get('id')} has no date")
    if match_date and match_date[:10] != own_date:
        raise MotdPickError(f"Match {match.get('id')} is on {own_date}, not {match_date[:10]}")
    if match.get("age_group_id") is None:
        # The age group is part of the slot key; production allows a match without one.
        raise MotdPickError(f"Match {match.get('id')} has no age group, so it cannot be Match of the Day")
    if age_group_id is not None and match.get("age_group_id") != age_group_id:
        raise MotdPickError(f"Match {match.get('id')} is in age group {match.get('age_group_id')}, not {age_group_id}")
    if stage is not None:
        own_stage, _ = stage_of(match)
        if stage != own_stage:
            raise MotdPickError(f"Match {match.get('id')} is in stage {own_stage or '(none)'}, not {stage}")
    return own_date


def _slot_order(pick: dict[str, Any]) -> tuple[str, int, str, bool, int]:
    # Within a slot a stored pick comes first: it is the slot's `motd`, and an
    # automatic final (SB-1989) is shown beside it, never in its place.
    return (
        str(pick["match_date"]),
        pick.get("age_group_id") or 0,
        pick.get("stage") or "",
        bool(pick.get("auto")),
        (pick.get("match") or {}).get("id") or 0,
    )


# The knockout round that features itself (SB-1989): a cup final is its day's
# Match of the Day for its bracket with nobody picking it.
AUTO_ROUND = "final"


def final_pick(match: dict[str, Any]) -> dict[str, Any] | None:
    """A cup final as an automatic Match of the Day pick, or None when it cannot be one.

    Pure. The pick has the stored picks' shape, with ``auto`` True and no
    picker, and a blurb naming the age group, the stage and the bracket —
    "U17 AD Cup final · Bracket A". A match that is not a final, or that has
    no day or age group, is not one.
    """
    if match.get("tournament_round") != AUTO_ROUND:
        return None
    day = str(match.get("match_date") or "")[:10]
    if not day or match.get("age_group_id") is None:
        return None
    stage, label = stage_of(match)
    parsed = match_stage_of(match.get("tournament_round"), match.get("tournament_group"))
    bracket = parsed.group if parsed is not None else None
    age = match.get("age_group_name")
    # A final in no competition has the round itself as its stage label.
    stage_name = label if label and label.casefold() != AUTO_ROUND else None
    head = " ".join(part for part in (age, stage_name) if part)
    blurb = f"{head} final" if head else "Final"
    if bracket:
        blurb += f" · {bracket}"
    return {
        "tournament_id": match.get("tournament_id"),
        "match_date": day,
        "age_group_id": match.get("age_group_id"),
        "age_group": age,
        "stage": stage,
        "stage_label": label,
        "blurb": blurb,
        "reasons": [{"text": "Cup final"}],
        "selected_by": None,
        "selected_by_service": None,
        "auto": True,
        "created_at": None,
        "updated_at": None,
        "match": match,
    }


def with_finals(picks: list[dict[str, Any]], finals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Stored picks plus every final not already one of them, in slot order (SB-1989)."""
    picked = {(p.get("match") or {}).get("id") for p in picks}
    extra = [f for f in finals if (f.get("match") or {}).get("id") not in picked]
    return sorted([*picks, *extra], key=_slot_order)


def in_slot(pick: dict[str, Any], age_group_id: int | None, stage: str | None) -> bool:
    """Whether a pick is in the named age group and stage; None names any."""
    if age_group_id is not None and pick.get("age_group_id") != age_group_id:
        return False
    return stage is None or pick.get("stage") == stage


class MotdDAO(BaseDAO):
    """Read and write the tournament_match_of_the_day table."""

    def __init__(self, connection_holder):
        super().__init__(connection_holder)
        self._match_dao = None

    @property
    def match_dao(self):
        """MatchDAO over the same connection, built on first use (see MotwDAO)."""
        if self._match_dao is None:
            from dao.match_dao import MatchDAO

            self._match_dao = MatchDAO(self.connection_holder)
        return self._match_dao

    def _matches(self, match_ids: list[int], *, include_test: bool) -> dict[int, dict[str, Any] | None]:
        """Each match by id, read at once rather than one after another (SB-2286).

        A tournament's picks are one match read each; with dozens of picks and a
        cold cache, in turn, the list took seconds. Same reads, same cache.
        """
        unique = list(dict.fromkeys(match_ids))
        if not unique:
            return {}
        with ThreadPoolExecutor(max_workers=min(MATCH_READ_WORKERS, len(unique)), thread_name_prefix="motd") as pool:
            found = pool.map(
                lambda match_id: self.match_dao.get_match_by_id(match_id, include_test=include_test), unique
            )
            return dict(zip(unique, found, strict=True))

    def _hydrate_all(self, rows: list[dict[str, Any]], *, include_test: bool) -> list[dict[str, Any]]:
        """Every row as a pick, its match read alongside the others; rows with no visible match drop out."""
        matches = self._matches([row["match_id"] for row in rows], include_test=include_test)
        picks = (self._hydrate(row, include_test=include_test, match=matches[row["match_id"]]) for row in rows)
        return [p for p in picks if p is not None]

    def _hydrate(
        self, row: dict[str, Any], *, include_test: bool, match: dict[str, Any] | object | None = _NOT_READ
    ) -> dict[str, Any] | None:
        if match is _NOT_READ:
            match = self.match_dao.get_match_by_id(row["match_id"], include_test=include_test)
        if match is None:
            # The pick outlived its match's visibility (a test match picked by
            # an admin, read by a visitor). Report no pick rather than a banner
            # with nothing in it.
            logger.info("MOTD row has no visible match", tournament_id=row["tournament_id"], match_id=row["match_id"])
            return None
        own_stage, label = stage_of(match)
        # A row written before SB-1927 stores no stage; report its match's.
        stage = row.get("stage") or own_stage
        return {
            "tournament_id": row["tournament_id"],
            "match_date": row["match_date"],
            # A row written before SB-1750 has no age group of its own.
            "age_group_id": row.get("age_group_id") or match.get("age_group_id"),
            "age_group": match.get("age_group_name"),
            "stage": stage,
            "stage_label": label if stage == own_stage else None,
            "blurb": row.get("blurb"),
            "reasons": row.get("reasons"),
            "selected_by": row.get("selected_by"),
            "selected_by_service": row.get("selected_by_service"),
            "created_at": row.get("created_at"),
            "updated_at": row.get("updated_at"),
            "auto": False,
            "match": match,
        }

    def _finals(self, tournament_id: int, *, match_date: str | None, include_test: bool) -> list[dict[str, Any]]:
        """The tournament's cup finals as automatic picks (SB-1989), on one day or every day.

        A failed read is logged and yields none: the stored picks still show.
        """
        try:
            query = (
                self.client.table(MATCHES_READ_RELATION)
                .select("id")
                .eq("tournament_id", tournament_id)
                .eq("tournament_round", AUTO_ROUND)
            )
            if match_date is not None:
                query = query.eq("match_date", match_date)
            if not include_test:
                query = query.eq("is_test", False)
            ids = [r["id"] for r in (query.execute().data or [])]
        except Exception:
            logger.exception("Could not read cup finals", tournament_id=tournament_id, match_date=match_date)
            return []
        out = []
        matches = self._matches(ids, include_test=include_test)
        for match_id in ids:
            match = matches[match_id]
            pick = final_pick(match) if match is not None else None
            if pick is not None:
                out.append(pick)
        return out

    def list_for_day(self, tournament_id: int, match_date: str, *, include_test: bool = False) -> list[dict[str, Any]]:
        """Every visible pick for one tournament day, by age group then stage.

        Empty is the ordinary answer — most days start without a pick.
        """
        try:
            response = (
                self.client.table(TABLE)
                .select("*")
                .eq("tournament_id", tournament_id)
                .eq("match_date", match_date)
                .execute()
            )
            stored = self._hydrate_all(response.data or [], include_test=include_test)
        except Exception:
            logger.exception("Could not read match of the day", tournament_id=tournament_id, match_date=match_date)
            stored = []
        return with_finals(stored, self._finals(tournament_id, match_date=match_date, include_test=include_test))

    def get_for_day(
        self,
        tournament_id: int,
        match_date: str,
        *,
        age_group_id: int | None = None,
        stage: str | None = None,
        include_test: bool = False,
    ) -> dict[str, Any] | None:
        """The pick for one slot, or None when nobody picked.

        Each of age group and stage narrows the day; the first remaining pick
        (by age group, then stage) is the answer — the only one a single-age,
        single-stage tournament has. A named age group or stage never yields
        another's pick.
        """
        picks = self.list_for_day(tournament_id, match_date, include_test=include_test)
        picks = [p for p in picks if in_slot(p, age_group_id, stage)]
        return picks[0] if picks else None

    def list_for_tournament(self, tournament_id: int, *, include_test: bool = False) -> list[dict[str, Any]]:
        """Every visible pick in a tournament, oldest day first, then by age group and stage.

        Lets the tournament page choose "today" in the viewer's own timezone
        instead of the server guessing which day it is in Mesa.
        """
        try:
            response = (
                self.client.table(TABLE).select("*").eq("tournament_id", tournament_id).order("match_date").execute()
            )
        except Exception:
            logger.exception("Could not list matches of the day", tournament_id=tournament_id)
            return []
        stored = self._hydrate_all(response.data or [], include_test=include_test)
        return with_finals(stored, self._finals(tournament_id, match_date=None, include_test=include_test))

    def set_for_match(
        self,
        tournament_id: int,
        match_id: int,
        *,
        match_date: str | None = None,
        age_group_id: int | None = None,
        stage: str | None = None,
        blurb: str | None = None,
        reasons: list[dict[str, Any]] | None = None,
        selected_by: str | None = None,
        selected_by_service: str | None = None,
    ) -> dict[str, Any] | None:
        """Pick a match for its tournament day, age group and stage, replacing that slot's pick.

        The slot comes from the match: picking a U16 AD Cup match never
        touches the U15 pick or the U16 Showcase pick. `match_date`,
        `age_group_id` and `stage` are guards only. A service account's pick
        records `selected_by_service` with `selected_by` null (SB-1925).

        Returns None when the match does not exist (the endpoint's 404).
        Raises MotdPickError when it exists but cannot be this slot's pick,
        and MotdWriteError when the pick could not be stored.
        """
        match = self.match_dao.get_match_by_id(match_id, include_test=True)
        if match is None:
            return None

        day = check_pick(match, tournament_id, match_date, age_group_id, stage)
        slot_age = match.get("age_group_id")
        slot_stage, _ = stage_of(match)
        payload = {
            "tournament_id": tournament_id,
            "match_date": day,
            "age_group_id": slot_age,
            "stage": slot_stage,
            "match_id": match_id,
            "blurb": blurb,
            "reasons": reasons,
            "selected_by": selected_by,
            "selected_by_service": selected_by_service,
            "updated_at": "now()",
        }
        try:
            self.client.table(TABLE).upsert(payload, on_conflict=SLOT_CONFLICT).execute()
        except Exception as e:
            logger.exception("Could not set match of the day", tournament_id=tournament_id, match_id=match_id)
            raise MotdWriteError("Could not store match of the day") from e

        pick = self.get_for_day(tournament_id, day, age_group_id=slot_age, stage=slot_stage, include_test=True)
        if pick is None:
            logger.error("Match of the day not readable after write", tournament_id=tournament_id, match_id=match_id)
            raise MotdWriteError("Could not read back match of the day")
        return pick

    def clear_day(
        self,
        tournament_id: int,
        match_date: str,
        *,
        age_group_id: int | None = None,
        stage: str | None = None,
    ) -> int:
        """Unpick a slot, or every slot of the day that the age group and stage given match.

        Neither named clears the whole day; an age group alone clears every
        stage in it; a stage alone clears it in every age group.

        The number of picks that went away; 0 when none was there. Raises
        MotdWriteError when the delete itself failed, so a pick that is still
        there is never reported as cleared.
        """
        try:
            query = self.client.table(TABLE).delete().eq("tournament_id", tournament_id).eq("match_date", match_date)
            if age_group_id is not None:
                query = query.eq("age_group_id", age_group_id)
            if stage is not None:
                query = query.eq("stage", stage)
            return len(query.execute().data or [])
        except Exception as e:
            logger.exception(
                "Could not clear match of the day",
                tournament_id=tournament_id,
                match_date=match_date,
                age_group_id=age_group_id,
                stage=stage,
            )
            raise MotdWriteError("Could not clear match of the day") from e
