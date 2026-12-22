"""Cup finals feature themselves as Match of the Day (SB-1989).

A final is its day's pick for its bracket without anyone picking it, so two
brackets' finals in one slot are two banners. A stored pick stays the slot's
`motd`; a final already picked is not doubled.
"""

from unittest.mock import MagicMock

import pytest

from dao.motd_dao import MotdDAO, final_pick, with_finals

pytestmark = [pytest.mark.unit, pytest.mark.backend]

FEST = 9
U17 = 5


def match(mid, round_key="final", group="AD · Cup Bracket A", **over):
    return {
        "id": mid,
        "tournament_id": FEST,
        "match_date": "2026-12-04",
        "age_group_id": U17,
        "age_group_name": "U17",
        "tournament_round": round_key,
        "tournament_group": group,
        **over,
    }


FINAL_A = match(13865)
FINAL_B = match(13867, group="AD · Cup Bracket B")
STORED_ROW = {
    "id": 1,
    "tournament_id": FEST,
    "match_date": "2026-12-04",
    "age_group_id": U17,
    "stage": "ad_cup",
    "match_id": 13865,
    "blurb": "Picked by hand",
}


class TestFinalPick:
    def test_a_final_is_an_automatic_pick_for_its_bracket(self):
        pick = final_pick(FINAL_A)
        assert pick["auto"] is True
        assert pick["stage"] == "ad_cup"
        assert pick["match_date"] == "2026-12-04"
        assert pick["age_group_id"] == U17
        assert pick["blurb"] == "U17 AD Cup final · Bracket A"
        assert pick["selected_by"] is None and pick["selected_by_service"] is None
        assert pick["match"] is FINAL_A

    @pytest.mark.parametrize("round_key", ["semifinal", "quarterfinal", "third_place", "group_stage", None])
    def test_only_a_final_features_itself(self, round_key):
        assert final_pick(match(1, round_key=round_key)) is None

    def test_a_final_without_a_day_or_age_group_is_not_a_pick(self):
        assert final_pick(match(1, match_date=None)) is None
        assert final_pick(match(1, age_group_id=None)) is None

    def test_a_final_with_no_bracket_names_none(self):
        assert final_pick(match(1, group=None))["blurb"] == "U17 final"


class TestWithFinals:
    def test_finals_join_the_stored_picks_after_them_in_their_slot(self):
        stored = {**final_pick(FINAL_A), "auto": False, "blurb": "Picked by hand"}
        out = with_finals([stored], [final_pick(FINAL_A), final_pick(FINAL_B)])
        assert [(p["match"]["id"], p["auto"]) for p in out] == [(13865, False), (13867, True)]

    def test_a_stored_pick_stays_first_in_its_slot(self):
        stored = {**final_pick(match(500)), "match": match(500, round_key="semifinal"), "auto": False}
        out = with_finals([stored], [final_pick(FINAL_B)])
        assert out[0]["match"]["id"] == 500


def _dao(stored_rows, final_ids, matches):
    dao = object.__new__(MotdDAO)
    dao.connection_holder = MagicMock()

    def table(name):
        t = MagicMock()
        for method in ("select", "eq", "order"):
            getattr(t, method).return_value = t
        rows = stored_rows if name == "tournament_match_of_the_day" else [{"id": i} for i in final_ids]
        t.execute.return_value = MagicMock(data=rows)
        return t

    dao.client = MagicMock()
    dao.client.table.side_effect = table
    match_dao = MagicMock()
    match_dao.get_match_by_id.side_effect = lambda match_id, include_test=False: matches.get(match_id)
    dao._match_dao = match_dao
    return dao


class TestDaoReads:
    MATCHES = {13865: FINAL_A, 13867: FINAL_B}

    def test_an_unpicked_final_day_shows_both_finals(self):
        picks = _dao([], [13865, 13867], self.MATCHES).list_for_day(FEST, "2026-12-04")
        assert [p["match"]["id"] for p in picks] == [13865, 13867]
        assert all(p["auto"] for p in picks)

    def test_a_picked_final_is_not_doubled(self):
        picks = _dao([STORED_ROW], [13865, 13867], self.MATCHES).list_for_day(FEST, "2026-12-04")
        assert [(p["match"]["id"], p["auto"]) for p in picks] == [(13865, False), (13867, True)]
        assert picks[0]["blurb"] == "Picked by hand"

    def test_the_tournament_list_includes_finals(self):
        picks = _dao([], [13867], self.MATCHES).list_for_tournament(FEST)
        assert [p["match"]["id"] for p in picks] == [13867]

    def test_a_hidden_final_is_left_out(self):
        assert _dao([], [13867], {}).list_for_day(FEST, "2026-12-04") == []

    def test_a_failed_finals_read_still_shows_stored_picks(self):
        dao = _dao([STORED_ROW], [], self.MATCHES)
        original = dao.client.table.side_effect

        def table(name):
            t = original(name)
            if name != "tournament_match_of_the_day":
                t.execute.side_effect = RuntimeError("down")
            return t

        dao.client.table.side_effect = table
        picks = dao.list_for_day(FEST, "2026-12-04")
        assert [p["match"]["id"] for p in picks] == [13865]


class TestConcurrentMatchReads:
    """SB-2286: a tournament's picks read their matches at once, not one after another."""

    def _picks(self, n):
        rows = [{**STORED_ROW, "id": i, "match_id": 20000 + i} for i in range(n)]
        matches = {20000 + i: match(20000 + i, round_key="group_stage") for i in range(n)}
        return rows, matches

    def test_every_pick_keeps_its_own_match_in_stored_order(self):
        rows, matches = self._picks(12)
        picks = _dao(rows, [], matches).list_for_tournament(FEST)
        assert [p["match"]["id"] for p in picks] == [r["match_id"] for r in rows]

    def test_the_reads_overlap(self):
        import threading
        import time

        rows, matches = self._picks(12)
        dao = _dao(rows, [], matches)
        in_flight, peak, lock = 0, 0, threading.Lock()

        def slow(match_id, include_test=False):
            nonlocal in_flight, peak
            with lock:
                in_flight += 1
                peak = max(peak, in_flight)
            time.sleep(0.03)
            with lock:
                in_flight -= 1
            return matches.get(match_id)

        dao._match_dao.get_match_by_id.side_effect = slow
        dao.list_for_tournament(FEST)
        assert peak > 1

    def test_a_match_read_once_serves_every_pick_of_it(self):
        rows = [STORED_ROW, {**STORED_ROW, "id": 2, "stage": "showcase"}]
        dao = _dao(rows, [], {13865: FINAL_A})
        dao.list_for_tournament(FEST)
        reads = [c.args[0] for c in dao._match_dao.get_match_by_id.call_args_list]
        assert reads.count(13865) == 1

    def test_a_pick_whose_match_is_not_visible_still_drops_out(self):
        rows, matches = self._picks(3)
        del matches[20001]
        picks = _dao(rows, [], matches).list_for_tournament(FEST)
        assert [p["match"]["id"] for p in picks] == [20000, 20002]
