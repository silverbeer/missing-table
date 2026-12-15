"""The tournament tools over mt-mcp (SB-2181): listed for readers, typed results."""

import pytest
from mt_mcp_harness import served
from tournament_fakes import IFA, LIVE_SCORED, FakeEvents, deps

pytestmark = [pytest.mark.unit, pytest.mark.backend]

TOOLS = {"list_tournaments", "get_tournament", "get_tournament_matches", "get_tournament_standings"}


class TestOverMcp:
    async def test_a_fan_can_list_and_call_them(self):
        async with served(deps()) as s, s.session("fan") as session:
            names = {t.name for t in (await session.list_tools()).tools}
            listed = (await session.call_tool("list_tournaments", {})).structured_content
        assert names >= TOOLS
        assert listed["tournaments"][0]["name"] == "2026 MLS NEXT Fest"

    async def test_structure_then_matches_then_table(self):
        async with served(deps(events=FakeEvents(LIVE_SCORED))) as s, s.session("fan") as session:
            structure = (
                await session.call_tool("get_tournament", {"tournament_id": 9, "age_group": "U15"})
            ).structured_content
            matches = (
                await session.call_tool(
                    "get_tournament_matches",
                    {"tournament_id": 9, "age_group": "U15", "competition": "showcase", "team_id": IFA},
                )
            ).structured_content
            table = (
                await session.call_tool(
                    "get_tournament_standings",
                    {"tournament_id": 9, "age_group": "U15", "competition": "showcase", "group": "Group 1"},
                )
            ).structured_content
        comps = [c["key"] for c in structure["age_groups"][0]["competitions"]]
        assert comps == ["ga_cup_qualifier", "showcase", "ad_cup", "showcase_consolation"]
        group = matches["competitions"][0]["groups"][0]
        assert group["label"] == "Group 1" and group["league"] == "Homegrown"
        shootout = next(m for m in group["matches"] if m["match_id"] == 105)
        assert shootout["decided_by"] == "shootout"
        assert [g["scorer"] for g in shootout["goals"]] == ["#10 Tomoya M.", None, "#7 Ethan G.", None]
        assert table["tables"][0]["rows"][0]["team"]["name"] == "IFA"

    async def test_input_schemas(self):
        async with served(deps()) as s, s.session("fan") as session:
            tools = {t.name: t for t in (await session.list_tools()).tools}
        props = tools["get_tournament_matches"].input_schema["properties"]
        assert set(props) == {
            "tournament_id", "age_group", "competition", "group", "round", "team_id", "on_date", "limit", "offset",
        }  # fmt: skip
        assert props["limit"]["maximum"] == 200
        assert tools["get_tournament_matches"].input_schema["required"] == ["tournament_id", "age_group"]
        assert set(tools["get_tournament_standings"].input_schema["required"]) == {
            "tournament_id", "age_group", "competition",
        }  # fmt: skip

    async def test_a_crash_is_a_generic_message(self, monkeypatch):
        import mt_tools.tournaments as mod

        def boom(_deps):
            raise RuntimeError("secret detail")

        monkeypatch.setattr(mod, "_season_names", boom)
        async with served(deps()) as s, s.session("fan") as session:
            result = await session.call_tool("list_tournaments", {})
        assert result.is_error
        assert "secret" not in str(result.content)
