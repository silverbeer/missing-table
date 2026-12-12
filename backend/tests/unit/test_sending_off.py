"""Sendings-off and suspensions in live scoring (SB-2116).

The case that prompted it, 2026-12-11 (IFA U15 HG, match 12669): #32 got two
yellows at 30+1', MT did not send him off, the scorer added the red by hand,
and later a sub replaced him, putting IFA back to 11.
"""

from unittest.mock import patch

import pytest

import sending_off as so

pytestmark = [pytest.mark.unit, pytest.mark.backend]

IFA, ALBION = 19, 568
DECLAN, BENJAMIN, HAYDEN = 365, 363, 606
CLIENT_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def card(kind, player_id=DECLAN, team_id=IFA, name="Declan M", eid=1, deleted=False):
    return {
        "id": eid,
        "event_type": kind,
        "team_id": team_id,
        "player_id": player_id,
        "player_name": name,
        "is_deleted": deleted,
    }


Y = so.YELLOW
R = so.RED


class TestRules:
    def test_two_yellows_send_a_player_off(self):
        key = so.player_key(IFA, DECLAN, "Declan M")
        assert not so.is_sent_off([card(Y)], key)
        assert so.is_sent_off([card(Y), card(Y, eid=2)], key)
        assert so.sent_off_ids([card(Y), card(Y, eid=2)]) == {DECLAN}

    def test_a_straight_red_sends_a_player_off(self):
        assert so.sent_off_ids([card(R)]) == {DECLAN}

    def test_a_deleted_card_does_not_count(self):
        assert so.sent_off_ids([card(Y), card(Y, eid=2, deleted=True)]) == set()

    def test_yellows_to_two_players_send_nobody_off(self):
        assert so.sent_off_ids([card(Y), card(Y, player_id=BENJAMIN, name="Benjamin S", eid=2)]) == set()

    def test_an_unrostered_player_is_known_by_team_and_name(self):
        a = card(Y, player_id=None, team_id=ALBION, name="  #7  ")
        b = card(Y, player_id=None, team_id=ALBION, name="#7", eid=2)
        key = so.player_key(ALBION, None, "#7")
        assert so.is_sent_off([a, b], key)
        # Same name on the other team is someone else.
        assert not so.is_sent_off([a, b], so.player_key(IFA, None, "#7"))
        assert so.player_key(IFA, None, " ") is None

    def test_the_second_yellow_red_has_a_stable_client_id(self):
        first = so.second_yellow_client_id(CLIENT_ID)
        assert first == so.second_yellow_client_id(CLIENT_ID)
        assert first != CLIENT_ID and len(first) == 36
        assert so.second_yellow_client_id(None) is None


class TestSubstitutions:
    def test_a_sent_off_player_cannot_be_replaced(self):
        # The 45' sub on 2026-12-11: Benjamin S on for Declan M.
        events = [card(Y), card(Y, eid=2), card(R, eid=3)]
        assert "plays one short" in so.substitution_refusal(events, BENJAMIN, DECLAN)

    def test_a_sent_off_player_cannot_come_back_on(self):
        events = [card(R)]
        assert "can't come back on" in so.substitution_refusal(events, DECLAN, HAYDEN)

    def test_anyone_else_may_be_substituted(self):
        assert so.substitution_refusal([card(Y)], BENJAMIN, HAYDEN) is None
        assert so.substitution_refusal([card(Y)], DECLAN, HAYDEN) is None


class TestSuspensions:
    def test_who_was_sent_off_in_a_match(self):
        events = [
            card(Y),
            card(Y, eid=2),
            card(R, eid=3),
            card(Y, player_id=BENJAMIN, name="Benjamin S", eid=4),
            card(R, player_id=99, team_id=ALBION, name="Opp", eid=5),
        ]
        assert so.red_carded_players(events, IFA) == [{"player_id": DECLAN, "player_name": "Declan M"}]

    def test_two_yellows_with_no_red_recorded_still_count(self):
        # Data from before SB-2116 may have the yellows and no red.
        assert so.red_carded_players([card(Y), card(Y, eid=2)], IFA)[0]["player_id"] == DECLAN

    def test_the_previous_match_is_the_last_one_played_before(self):
        current = {"id": 3, "match_date": "2026-12-12", "scheduled_kickoff": "2026-12-12T15:00:00Z"}
        candidates = [
            current,
            {"id": 2, "match_date": "2026-12-11", "match_status": "completed"},
            {"id": 1, "match_date": "2026-12-10", "match_status": "completed"},
            {"id": 9, "match_date": "2026-12-12", "match_status": "scheduled"},
        ]
        assert so.previous_match(candidates, current)["id"] == 2

    def test_an_earlier_kickoff_the_same_day_counts(self):
        current = {"id": 3, "match_date": "2026-12-12", "scheduled_kickoff": "2026-12-12T15:00:00Z"}
        morning = {
            "id": 2,
            "match_date": "2026-12-12",
            "scheduled_kickoff": "2026-12-12T09:00:00Z",
            "match_status": "completed",
        }
        undated_kickoff = {"id": 4, "match_date": "2026-12-12", "match_status": "completed"}
        assert so.previous_match([morning, undated_kickoff], current)["id"] == 2

    def test_an_unplayed_or_first_match_has_no_previous(self):
        current = {"id": 3, "match_date": "2026-12-12"}
        assert so.previous_match([{"id": 2, "match_date": "2026-12-11", "match_status": "postponed"}], current) is None
        assert so.previous_match([], current) is None


# ── Endpoints, with the DAOs mocked ────────────────────────────────────────

ROSTER = {
    DECLAN: {"id": DECLAN, "team_id": IFA, "jersey_number": 32, "display_name": "Declan M"},
    BENJAMIN: {"id": BENJAMIN, "team_id": IFA, "jersey_number": 8, "display_name": "Benjamin S"},
    HAYDEN: {"id": HAYDEN, "team_id": IFA, "jersey_number": 14, "display_name": "hayden"},
}


def _match(**kw):
    m = {
        "id": 12669,
        "home_team_id": ALBION,
        "away_team_id": IFA,
        "home_team_name": "ALBION SC Los Angeles",
        "away_team_name": "IFA",
        "match_status": "live",
        "kickoff_time": "2026-12-11T22:00:00+00:00",
        "halftime_start": None,
        "second_half_start": None,
        "match_end_time": None,
        "half_duration": 30,
        "age_group_id": 3,
        "match_date": "2026-12-11",
    }
    m.update(kw)
    return m


@pytest.fixture
def api():
    from fastapi.testclient import TestClient

    from app import app
    from auth import get_current_user_required, require_match_management_permission

    user = {"user_id": "u1", "id": "u1", "username": "tom", "role": "admin"}
    app.dependency_overrides[require_match_management_permission] = lambda: user
    app.dependency_overrides[get_current_user_required] = lambda: user
    with (
        patch("app.match_dao") as match_dao,
        patch("app.match_event_dao") as events,
        patch("app.player_stats_dao") as stats,
        patch("app.roster_dao") as roster,
        patch("app.auth_manager") as auth,
        patch("app.notify_event_task") as notify,
    ):
        match_dao.get_match_by_id.return_value = _match()
        auth.can_edit_match.return_value = True
        roster.get_player_by_id.side_effect = lambda pid: ROSTER.get(pid)
        events.get_event_by_client_id.return_value = None
        events.get_events.return_value = []
        created = []

        def create_event(**kw):
            e = {"id": 800 + len(created), "is_deleted": False, **kw}
            created.append(e)
            return e

        events.create_event.side_effect = create_event
        stats.get_or_create_match_stats.return_value = {"yellow_cards": 0, "red_cards": 0}
        try:
            yield {
                "client": TestClient(app),
                "events": events,
                "created": created,
                "stats": stats,
                "notify": notify,
                "match_dao": match_dao,
            }
        finally:
            app.dependency_overrides.clear()


def _post_card(api, kind, player_id=DECLAN, client_id=CLIENT_ID):
    return api["client"].post(
        "/api/matches/12669/live/card",
        json={"team_id": IFA, "player_id": player_id, "card_type": kind, "client_event_id": client_id},
    )


class TestCardEndpoint:
    def test_a_first_yellow_is_just_a_yellow(self, api):
        r = _post_card(api, Y)
        assert r.status_code == 200
        assert [e["event_type"] for e in api["created"]] == [Y]
        assert "sending_off" not in r.json()

    def test_a_second_yellow_records_the_red(self, api):
        api["events"].get_events.return_value = [card(Y, eid=763)]
        r = _post_card(api, Y)
        assert r.status_code == 200
        assert [e["event_type"] for e in api["created"]] == [Y, R]
        red = api["created"][1]
        assert red["message"] == "RED CARD: Declan M (2nd yellow)"
        assert red["client_event_id"] == so.second_yellow_client_id(CLIENT_ID)
        assert r.json()["sending_off"]["event_type"] == R
        # Fans are told about the red, not just the yellow.
        assert [c.args[0] for c in api["notify"].call_args_list] == [Y, R]

    def test_a_replayed_second_yellow_finds_its_red(self, api):
        api["events"].get_events.return_value = [card(Y, eid=763)]
        stored_red = card(R, eid=900)
        api["events"].get_event_by_client_id.side_effect = lambda cid: (
            stored_red if cid == so.second_yellow_client_id(CLIENT_ID) else None
        )
        r = _post_card(api, Y)
        assert [e["event_type"] for e in api["created"]] == [Y]
        assert r.json()["sending_off"]["id"] == 900

    def test_a_red_after_the_second_yellow_is_the_same_red(self, api):
        # An app that still posts its own red after the second yellow.
        auto_red = card(R, eid=765)
        api["events"].get_events.return_value = [card(Y, eid=763), card(Y, eid=764), auto_red]
        r = _post_card(api, R, client_id="ffffffff-bbbb-cccc-dddd-eeeeeeeeeeee")
        assert r.status_code == 200
        assert r.json()["id"] == 765
        api["events"].create_event.assert_not_called()

    def test_a_yellow_for_a_sent_off_player_is_refused(self, api):
        api["events"].get_events.return_value = [card(R, eid=765)]
        r = _post_card(api, Y)
        assert r.status_code == 409
        api["events"].create_event.assert_not_called()


class TestSubstitutionEndpoint:
    def _sub(self, api, player_in, player_out):
        return api["client"].post(
            "/api/matches/12669/live/substitution",
            json={"team_id": IFA, "player_in_id": player_in, "player_out_id": player_out},
        )

    def test_replacing_a_sent_off_player_is_409(self, api):
        api["events"].get_events.return_value = [card(Y), card(Y, eid=2), card(R, eid=3)]
        r = self._sub(api, BENJAMIN, DECLAN)
        assert r.status_code == 409
        assert "one short" in r.json()["detail"]
        api["events"].create_event.assert_not_called()

    def test_bringing_a_sent_off_player_back_is_409(self, api):
        api["events"].get_events.return_value = [card(R)]
        assert self._sub(api, DECLAN, HAYDEN).status_code == 409

    def test_an_ordinary_sub_still_works(self, api):
        api["events"].get_events.return_value = [card(Y)]
        r = self._sub(api, HAYDEN, BENJAMIN)
        assert r.status_code == 200
        assert api["created"][0]["event_type"] == "substitution"


class TestSuspensionRisk:
    URL = "/api/matches/12853/suspension-risk/19"

    def test_lists_who_was_sent_off_last_match(self, api):
        tomorrow = _match(
            id=12853, home_team_id=777, away_team_id=IFA, match_date="2026-12-12", match_status="scheduled"
        )
        tonight = _match(match_status="completed")
        api["match_dao"].get_match_by_id.side_effect = lambda mid, include_test=False: {
            12853: tomorrow,
            12669: tonight,
        }.get(mid)
        api["match_dao"].get_team_matches_through.return_value = [
            {
                "id": 12853,
                "match_date": "2026-12-12",
                "match_status": "scheduled",
                "home_team_id": 777,
                "away_team_id": IFA,
            },
            {
                "id": 12669,
                "match_date": "2026-12-11",
                "match_status": "completed",
                "home_team_id": ALBION,
                "away_team_id": IFA,
            },
        ]
        api["events"].get_events.return_value = [card(Y), card(Y, eid=2), card(R, eid=3)]
        r = api["client"].get(self.URL)
        assert r.status_code == 200
        body = r.json()
        assert body["previous_match"]["id"] == 12669
        assert body["previous_match"]["opponent"] == "ALBION SC Los Angeles"
        assert body["players"] == [{"player_id": DECLAN, "player_name": "Declan M", "jersey_number": 32}]
        api["match_dao"].get_team_matches_through.assert_called_once_with(IFA, 3, "2026-12-12")

    def test_nobody_to_flag_is_200_and_empty(self, api):
        api["match_dao"].get_match_by_id.return_value = _match(id=12853, away_team_id=IFA, match_date="2026-12-12")
        api["match_dao"].get_team_matches_through.return_value = []
        r = api["client"].get(self.URL)
        assert r.status_code == 200
        assert r.json() == {"previous_match": None, "players": []}

    def test_a_team_not_in_the_match_is_400(self, api):
        api["match_dao"].get_match_by_id.return_value = _match(id=12853)
        assert api["client"].get("/api/matches/12853/suspension-risk/5").status_code == 400
