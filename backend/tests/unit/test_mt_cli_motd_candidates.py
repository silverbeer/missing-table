"""`mt tournament motd candidates` ranks a day's matches by knockout round (SB-1989)."""

from unittest.mock import MagicMock

import pytest
from rich.console import Console
from typer.testing import CliRunner

import mt_cli

pytestmark = [pytest.mark.unit, pytest.mark.backend]

runner = CliRunner()


def m(mid, round_key, home, away, group="AD · Cup Bracket A"):
    return {
        "id": mid,
        "age_group_name": "U17",
        "stage_key": "ad_cup",
        "stage_label": "AD Cup",
        "tournament_round": round_key,
        "tournament_group": group,
        "home_team_name": home,
        "away_team_name": away,
    }


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setattr(mt_cli, "console", Console(width=140))
    client = MagicMock()
    client.get_tournament_matches.return_value = {
        "matches": [
            m(1, "round_of_16", "Alpha", "Bravo"),
            m(2, "final", "Syracuse", "Sparta"),
            m(3, "semifinal", "Charlie", "Delta"),
            m(4, "final", "Delco", "Laguna", group="AD · Cup Bracket B"),
        ],
        "total": 4,
    }
    client.get_tournament_motd.return_value = {
        "picks": [
            {"age_group": "U17", "stage": "ad_cup", "auto": False, "match": {"id": 2}},
            {"age_group": "U17", "stage": "ad_cup", "auto": True, "match": {"id": 4}},
        ]
    }
    monkeypatch.setattr(mt_cli, "get_client", lambda: (client, None))
    return client


def test_finals_list_first_and_are_tagged(cli):
    result = runner.invoke(mt_cli.app, ["tournament", "motd", "candidates", "-T", "9", "-d", "2026-12-04"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert out.index("Syracuse") < out.index("Charlie") < out.index("Alpha")
    assert "FINAL" in out and "SF" in out and "R16" in out


def test_every_pick_in_a_slot_is_shown_with_how_it_was_made(cli):
    result = runner.invoke(mt_cli.app, ["tournament", "motd", "candidates", "-T", "9", "-d", "2026-12-04"])
    assert "picked #2" in result.output
    assert "auto: cup final #4" in result.output


def test_round_rank_puts_non_knockout_last():
    assert mt_cli._motd_round_rank({"tournament_round": "final"}) == 0
    assert mt_cli._motd_round_rank({"tournament_round": "group_stage"}) > mt_cli._motd_round_rank(
        {"tournament_round": "round_of_32"}
    )
    assert mt_cli._motd_round_rank({}) == mt_cli._motd_round_rank({"tournament_round": "showcase"})
