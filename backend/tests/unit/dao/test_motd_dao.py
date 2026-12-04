"""MotdDAO and check_pick — Tournament Match of the Day (SB-1559, SB-1750).

One pick per (tournament, day, age group). The rules worth pinning are which
match may be a slot's pick, that one age group's pick never stands in for
another's, and the ways a stored pick can fail to be showable.
"""

from unittest.mock import MagicMock

import pytest

from dao.motd_dao import MotdDAO, MotdPickError, MotdWriteError, check_pick, in_slot, stage_of

FEST = 12
U15 = 3
U16 = 4

MATCH = {
    "id": 501,
    "match_date": "2026-12-04",
    "tournament_id": FEST,
    "age_group_id": U15,
    "age_group_name": "U15",
    "tournament_name": "MLS NEXT Fest 2026",
    "home_team_name": "IFA",
    "away_team_name": "Cedar Stars Bergen",
}

ROW = {
    "id": 1,
    "tournament_id": FEST,
    "match_date": "2026-12-04",
    "age_group_id": U15,
    "match_id": 501,
    "blurb": "Northeast leaders meet in the desert.",
    "reasons": [{"text": "Both unbeaten in league play", "kind": "form"}],
    "selected_by": "admin-uuid",
    "created_at": "2026-12-04T13:00:00Z",
    "updated_at": "2026-12-04T13:00:00Z",
}

U16_MATCH = {**MATCH, "id": 502, "age_group_id": U16, "age_group_name": "U16"}
U16_ROW = {**ROW, "id": 2, "age_group_id": U16, "match_id": 502}
MATCHES = {501: MATCH, 502: U16_MATCH}


def _dao(table_data=None, table_error=None, match=MATCH):
    dao = object.__new__(MotdDAO)
    dao.connection_holder = MagicMock()

    table = MagicMock()
    for method in ("select", "eq", "limit", "order", "upsert", "delete"):
        getattr(table, method).return_value = table
    table.execute.return_value = MagicMock(data=table_data)
    if table_error:
        table.execute.side_effect = table_error

    # The cup-finals read (SB-1989) goes to the matches relation: none here,
    # so these tests see only stored picks. tests/unit/dao/test_motd_finals.py
    # covers finals.
    finals = MagicMock()
    for method in ("select", "eq"):
        getattr(finals, method).return_value = finals
    finals.execute.return_value = MagicMock(data=[])

    dao.client = MagicMock()
    dao.client.table.side_effect = lambda name: table if name == "tournament_match_of_the_day" else finals
    dao._table = table

    match_dao = MagicMock()
    match_dao.get_match_by_id.return_value = match
    dao._match_dao = match_dao
    return dao


def _two_ages(rows):
    """A day at a multi-age tournament: each row hydrates with its own match."""
    dao = _dao(table_data=rows)
    dao._match_dao.get_match_by_id.side_effect = lambda match_id, include_test=False: MATCHES[match_id]
    return dao


@pytest.mark.unit
class TestCheckPick:
    def test_a_match_in_the_tournament_is_picked_for_its_own_day(self):
        assert check_pick(MATCH, FEST) == "2026-12-04"

    def test_a_match_from_another_tournament_is_rejected(self):
        with pytest.raises(MotdPickError, match="not in tournament 99"):
            check_pick(MATCH, 99)

    def test_a_league_match_with_no_tournament_is_rejected(self):
        with pytest.raises(MotdPickError):
            check_pick({**MATCH, "tournament_id": None}, FEST)

    def test_the_day_guard_catches_a_match_from_a_different_day(self):
        # Picking for Dec 5 and passing Dec 4's match is the mistake this exists for.
        with pytest.raises(MotdPickError, match="on 2026-12-04, not 2026-12-05"):
            check_pick(MATCH, FEST, "2026-12-05")

    def test_the_day_guard_accepts_a_timestamp(self):
        assert check_pick({**MATCH, "match_date": "2026-12-04T19:30:00Z"}, FEST, "2026-12-04") == "2026-12-04"

    def test_a_match_without_a_date_is_rejected(self):
        with pytest.raises(MotdPickError, match="no date"):
            check_pick({**MATCH, "match_date": None}, FEST)

    def test_a_match_without_an_age_group_is_rejected(self):
        # Production allows NULL matches.age_group_id; the slot key does not.
        with pytest.raises(MotdPickError, match="Match 501 has no age group"):
            check_pick({**MATCH, "age_group_id": None}, FEST)

    def test_a_match_without_an_age_group_is_rejected_whatever_slot_was_asked_for(self):
        with pytest.raises(MotdPickError, match="has no age group"):
            check_pick({**MATCH, "age_group_id": None}, FEST, age_group_id=U16)

    def test_the_age_guard_accepts_the_matchs_own_age_group(self):
        assert check_pick(MATCH, FEST, age_group_id=U15) == "2026-12-04"

    def test_the_age_guard_catches_a_match_from_another_age_group(self):
        # Picking the U16 slot and passing a U15 match.
        with pytest.raises(MotdPickError, match=f"in age group {U15}, not {U16}"):
            check_pick(MATCH, FEST, age_group_id=U16)


@pytest.mark.unit
class TestGetForDay:
    def test_returns_the_pick_with_its_match_and_reasons(self):
        result = _dao(table_data=[ROW]).get_for_day(FEST, "2026-12-04")
        assert result["match"]["id"] == 501
        assert result["reasons"] == ROW["reasons"]
        assert result["blurb"] == ROW["blurb"]

    def test_no_pick_is_none_not_an_error(self):
        assert _dao(table_data=[]).get_for_day(FEST, "2026-12-04") is None

    def test_reasons_never_provided_stay_null_not_empty(self):
        # null (never written) and [] (written, empty) are different states.
        result = _dao(table_data=[{**ROW, "reasons": None}]).get_for_day(FEST, "2026-12-04")
        assert result["reasons"] is None

    def test_a_pick_whose_match_is_hidden_reads_as_no_pick(self):
        # A test match picked by an admin, read by a visitor.
        assert _dao(table_data=[ROW], match=None).get_for_day(FEST, "2026-12-04") is None

    def test_a_database_error_reads_as_no_pick(self):
        assert _dao(table_error=RuntimeError("down")).get_for_day(FEST, "2026-12-04") is None

    def test_visitors_do_not_see_test_matches(self):
        dao = _dao(table_data=[ROW])
        dao.get_for_day(FEST, "2026-12-04")
        dao._match_dao.get_match_by_id.assert_called_with(501, include_test=False)

    def test_the_pick_carries_its_age_group(self):
        result = _dao(table_data=[ROW]).get_for_day(FEST, "2026-12-04")
        assert result["age_group_id"] == U15
        assert result["age_group"] == "U15"

    def test_each_age_group_gets_its_own_pick_on_the_same_day(self):
        dao = _two_ages([U16_ROW, ROW])
        assert dao.get_for_day(FEST, "2026-12-04", age_group_id=U15)["match"]["id"] == 501
        assert dao.get_for_day(FEST, "2026-12-04", age_group_id=U16)["match"]["id"] == 502

    def test_an_age_group_with_no_pick_is_none_not_another_ages_pick(self):
        # U15 has a pick that day; U16 must not borrow it.
        assert _dao(table_data=[ROW]).get_for_day(FEST, "2026-12-04", age_group_id=U16) is None

    def test_without_an_age_group_the_days_first_pick_by_age_is_returned(self):
        # What a single-age tournament, and a caller from before SB-1750, gets.
        assert _two_ages([U16_ROW, ROW]).get_for_day(FEST, "2026-12-04")["age_group_id"] == U15

    def test_a_legacy_row_without_an_age_group_takes_its_matchs(self):
        # Before the SB-1750 migration the column does not exist.
        legacy = {k: v for k, v in ROW.items() if k != "age_group_id"}
        dao = _dao(table_data=[legacy])
        assert dao.get_for_day(FEST, "2026-12-04")["age_group_id"] == U15
        assert dao.get_for_day(FEST, "2026-12-04", age_group_id=U15)["match"]["id"] == 501
        assert dao.get_for_day(FEST, "2026-12-04", age_group_id=U16) is None

    def test_reads_never_name_the_age_group_column(self):
        # So the public banner survives the gap before the migration runs.
        dao = _dao(table_data=[ROW])
        dao.get_for_day(FEST, "2026-12-04", age_group_id=U15)
        assert all(call.args[0] != "age_group_id" for call in dao._table.eq.call_args_list)
        dao._table.order.assert_not_called()


@pytest.mark.unit
class TestListForDay:
    def test_two_age_groups_on_one_day_are_two_picks_in_age_order(self):
        picks = _two_ages([U16_ROW, ROW]).list_for_day(FEST, "2026-12-04")
        assert [p["age_group_id"] for p in picks] == [U15, U16]
        assert [p["match"]["id"] for p in picks] == [501, 502]

    def test_an_unpicked_day_is_an_empty_list(self):
        assert _dao(table_data=[]).list_for_day(FEST, "2026-12-04") == []

    def test_a_database_error_is_an_empty_list(self):
        assert _dao(table_error=RuntimeError("down")).list_for_day(FEST, "2026-12-04") == []


@pytest.mark.unit
class TestListForTournament:
    def test_lists_picks_oldest_day_first(self):
        dao = _dao(table_data=[ROW, {**ROW, "id": 2, "match_date": "2026-12-05"}])
        picks = dao.list_for_tournament(FEST)
        assert [p["match_date"] for p in picks] == ["2026-12-04", "2026-12-05"]
        dao._table.order.assert_called_with("match_date")

    def test_two_age_groups_on_the_same_day_list_as_two_picks(self):
        picks = _two_ages([U16_ROW, ROW]).list_for_tournament(FEST)
        assert [(p["match_date"], p["age_group_id"]) for p in picks] == [("2026-12-04", U15), ("2026-12-04", U16)]

    def test_hidden_matches_are_dropped_from_the_list(self):
        assert _dao(table_data=[ROW], match=None).list_for_tournament(FEST) == []

    def test_a_database_error_is_an_empty_list(self):
        assert _dao(table_error=RuntimeError("down")).list_for_tournament(FEST) == []


@pytest.mark.unit
class TestSetForMatch:
    def test_upserts_on_tournament_the_matchs_own_day_and_its_age_group(self):
        dao = _dao(table_data=[ROW])
        result = dao.set_for_match(FEST, 501, blurb="x", reasons=[{"text": "y", "kind": None}], selected_by="admin")
        payload = dao._table.upsert.call_args.args[0]
        assert payload["match_date"] == "2026-12-04"
        assert payload["tournament_id"] == FEST
        assert payload["reasons"] == [{"text": "y", "kind": None}]
        assert payload["age_group_id"] == U15
        assert dao._table.upsert.call_args.kwargs["on_conflict"] == "tournament_id,match_date,age_group_id,stage"
        # MATCH has no round: a tournament without stages keeps one slot (SB-1927).
        assert payload["stage"] == ""
        assert result["match"]["id"] == 501

    def test_the_age_group_comes_from_the_match_when_none_is_passed(self):
        dao = _two_ages([U16_ROW])
        result = dao.set_for_match(FEST, 502)
        assert dao._table.upsert.call_args.args[0]["age_group_id"] == U16
        assert result["age_group_id"] == U16

    def test_a_mismatched_age_group_raises_before_writing(self):
        dao = _dao()
        with pytest.raises(MotdPickError, match="age group"):
            dao.set_for_match(FEST, 501, age_group_id=U16)
        dao._table.upsert.assert_not_called()

    def test_a_match_without_an_age_group_raises_before_writing(self):
        dao = _dao(match={**MATCH, "age_group_id": None})
        with pytest.raises(MotdPickError, match="no age group"):
            dao.set_for_match(FEST, 501)
        dao._table.upsert.assert_not_called()

    def test_a_failed_write_raises_instead_of_looking_like_an_unknown_match(self):
        # None means "no such match" (404); a write the database refused is not that.
        dao = _dao(table_error=RuntimeError('column "age_group_id" does not exist'))
        with pytest.raises(MotdWriteError) as raised:
            dao.set_for_match(FEST, 501)
        assert "age_group_id" not in str(raised.value)

    def test_a_pick_that_cannot_be_read_back_raises(self):
        with pytest.raises(MotdWriteError):
            _dao(table_data=[]).set_for_match(FEST, 501)

    def test_an_unknown_match_is_none(self):
        assert _dao(match=None).set_for_match(FEST, 999) is None

    def test_a_match_from_another_tournament_raises_before_writing(self):
        dao = _dao()
        with pytest.raises(MotdPickError):
            dao.set_for_match(99, 501)
        dao._table.upsert.assert_not_called()

    def test_picking_reads_the_match_including_test_fixtures(self):
        dao = _dao(table_data=[ROW])
        dao.set_for_match(FEST, 501)
        dao._match_dao.get_match_by_id.assert_any_call(501, include_test=True)


@pytest.mark.unit
class TestClearDay:
    def test_counts_the_rows_that_went_away(self):
        assert _dao(table_data=[ROW]).clear_day(FEST, "2026-12-04") == 1

    def test_zero_when_nothing_was_picked(self):
        assert _dao(table_data=[]).clear_day(FEST, "2026-12-04") == 0

    def test_without_an_age_group_every_pick_that_day_goes(self):
        dao = _dao(table_data=[ROW, U16_ROW])
        assert dao.clear_day(FEST, "2026-12-04") == 2
        assert [call.args for call in dao._table.eq.call_args_list] == [
            ("tournament_id", FEST),
            ("match_date", "2026-12-04"),
        ]

    def test_with_an_age_group_only_that_slot_goes(self):
        dao = _dao(table_data=[U16_ROW])
        assert dao.clear_day(FEST, "2026-12-04", age_group_id=U16) == 1
        dao._table.eq.assert_any_call("age_group_id", U16)

    def test_a_failed_delete_raises_instead_of_looking_like_nothing_was_picked(self):
        # 0 means "none was there"; a delete the database refused left the pick in place.
        dao = _dao(table_error=RuntimeError('column "age_group_id" does not exist'))
        with pytest.raises(MotdWriteError) as raised:
            dao.clear_day(FEST, "2026-12-04", age_group_id=U16)
        assert "age_group_id" not in str(raised.value)


# SB-1927: Fest rows as stored in production (tournament 9, 2026-12-08, U16).
U16_SHOWCASE_MATCH = {
    **U16_MATCH,
    "id": 601,
    "tournament_round": "group_stage",
    "tournament_group": "Fest - Showcase · Group 3",
}
U16_AD_CUP_MATCH = {**U16_MATCH, "id": 602, "tournament_round": "round_of_16", "tournament_group": "AD · Cup Bracket A"}
U16_GA_CUP_MATCH = {
    **U16_MATCH,
    "id": 603,
    "tournament_round": "round_of_16",
    "tournament_group": "GA Cup Qualifier Bracket B",
}
U16_GA_GROUP_MATCH = {
    **U16_MATCH,
    "id": 604,
    "tournament_round": "group_stage",
    "tournament_group": "GA Cup Qualifier · Group A",
}


@pytest.mark.unit
class TestStage:
    """The slot's stage is the match's stage key, the one the Stage chips use (SB-1927)."""

    def test_each_fest_competition_is_its_own_stage(self):
        assert stage_of(U16_SHOWCASE_MATCH)[0] == "fest_showcase"
        assert stage_of(U16_AD_CUP_MATCH) == ("ad_cup", "AD Cup")
        assert stage_of(U16_GA_CUP_MATCH)[0] == "ga_cup_qualifier"

    def test_a_competitions_group_play_and_knockout_share_one_stage(self):
        assert stage_of(U16_GA_GROUP_MATCH)[0] == stage_of(U16_GA_CUP_MATCH)[0]

    def test_a_match_with_no_round_has_no_stage(self):
        assert stage_of(MATCH) == ("", None)

    def test_a_mismatched_stage_guard_is_rejected(self):
        with pytest.raises(MotdPickError, match="stage ad_cup, not showcase"):
            check_pick(U16_AD_CUP_MATCH, FEST, stage="showcase")

    def test_a_matching_stage_guard_passes(self):
        assert check_pick(U16_AD_CUP_MATCH, FEST, stage="ad_cup") == "2026-12-04"

    def test_in_slot_names_age_group_and_stage_independently(self):
        pick = {"age_group_id": U16, "stage": "ad_cup"}
        assert in_slot(pick, None, None)
        assert in_slot(pick, U16, "ad_cup")
        assert not in_slot(pick, U16, "fest_showcase")
        assert not in_slot(pick, U15, "ad_cup")

    def test_the_pick_is_written_to_its_matchs_stage(self):
        row = {**U16_ROW, "match_id": 602, "stage": "ad_cup"}
        dao = _dao(table_data=[row], match=U16_AD_CUP_MATCH)
        result = dao.set_for_match(FEST, 602)
        assert dao._table.upsert.call_args.args[0]["stage"] == "ad_cup"
        assert result["stage"] == "ad_cup"
        assert result["stage_label"] == "AD Cup"

    def test_two_stages_in_one_age_group_are_both_listed(self):
        matches = {601: U16_SHOWCASE_MATCH, 602: U16_AD_CUP_MATCH}
        rows = [
            {**U16_ROW, "id": 7, "match_id": 602, "stage": "ad_cup"},
            {**U16_ROW, "id": 8, "match_id": 601, "stage": "fest_showcase"},
        ]
        dao = _dao(table_data=rows)
        dao._match_dao.get_match_by_id.side_effect = lambda match_id, include_test=False: matches[match_id]
        picks = dao.list_for_day(FEST, "2026-12-04")
        assert [p["stage"] for p in picks] == ["ad_cup", "fest_showcase"]
        assert dao.get_for_day(FEST, "2026-12-04", age_group_id=U16, stage="fest_showcase")["match"]["id"] == 601
        assert dao.get_for_day(FEST, "2026-12-04", age_group_id=U16, stage="ga_cup_qualifier") is None

    def test_a_row_from_before_the_migration_reports_its_matchs_stage(self):
        dao = _dao(table_data=[{**U16_ROW, "match_id": 602}], match=U16_AD_CUP_MATCH)
        assert dao.list_for_day(FEST, "2026-12-04")[0]["stage"] == "ad_cup"

    def test_a_service_pick_records_the_service(self):
        dao = _dao(table_data=[ROW])
        dao.set_for_match(FEST, 501, selected_by_service="motd-agent")
        payload = dao._table.upsert.call_args.args[0]
        assert payload["selected_by_service"] == "motd-agent"
        assert payload["selected_by"] is None

    def test_clearing_a_stage_filters_on_it(self):
        dao = _dao(table_data=[{"id": 7}])
        assert dao.clear_day(FEST, "2026-12-04", age_group_id=U16, stage="ad_cup") == 1
        dao._table.eq.assert_any_call("stage", "ad_cup")
