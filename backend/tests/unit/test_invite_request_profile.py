"""Who is asking for an invite (SB-2001): the pure rules."""

import pytest

from services.invite_request_profile import describe_requester, profile_error


@pytest.mark.unit
class TestProfileError:
    def test_complete_player(self):
        assert profile_error("player", "U15", "hg", 7) is None

    def test_jersey_zero_is_a_number(self):
        assert profile_error("player", "U15", "ad", 0) is None

    @pytest.mark.parametrize(
        ("age", "level", "number", "message"),
        [
            (None, "hg", 7, "Players: choose an age group."),
            ("U15", None, 7, "Players: choose HG or AD."),
            ("U15", "hg", None, "Players: enter a jersey number."),
        ],
    )
    def test_player_needs_one_team_exactly(self, age, level, number, message):
        assert profile_error("player", age, level, number) == message

    @pytest.mark.parametrize(("age", "level"), [(None, None), ("U16", None), ("U16", "ad")])
    def test_fan_may_follow_a_team_or_a_club(self, age, level):
        assert profile_error("fan", age, level, None) is None

    def test_fan_has_no_jersey_number(self):
        assert profile_error("fan", "U16", "ad", 9) == "Only players have a jersey number."

    @pytest.mark.parametrize(
        ("role", "age", "level", "number"),
        [
            (None, None, None, None),
            ("coach", None, None, None),
            ("fan", "15", None, None),
            ("fan", None, "homegrown", None),
            ("player", "U15", "hg", 100),
            ("player", "U15", "hg", -1),
        ],
    )
    def test_bad_values(self, role, age, level, number):
        assert profile_error(role, age, level, number) is not None

    def test_messages_never_name_the_league(self):
        cases = [("player", None, None, None), ("player", "U15", None, None), ("fan", None, "x", None)]
        for case in cases:
            message = profile_error(*case).lower()
            for word in ("homegrown", "academy", "mls"):
                assert word not in message


@pytest.mark.unit
class TestDescribe:
    def test_player(self):
        assert describe_requester("player", "U15", "hg", 7) == "Player · U15 HG · #7"

    def test_team_fan(self):
        assert describe_requester("fan", "U16", "ad", None) == "Fan · U16 AD"

    def test_club_fan(self):
        assert describe_requester("fan", None, None, None) == "Fan"

    def test_never_asked(self):
        assert describe_requester(None, None, None, None) is None
