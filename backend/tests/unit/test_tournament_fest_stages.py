"""Stages from the group's competition on every round (SB-1873, SB-1875).

Pure helpers in ``dao/tournament_filters.py``: the derivation every surface
shares (``match_stage_of``), the ``stages`` facet, the ``stage=`` filter and
the Group control's options. No database.

The fixture is MLS NEXT Fest as the scraper sends it — scraped fixtures, no
scores, no rosters — using the exact group strings match-scraper stores.
"""

from __future__ import annotations

import pytest

from dao.tournament_filters import (
    ROUND_SEQUENCE,
    STAGE_KEY_MAX_LENGTH,
    STAGE_KEY_PATTERN,
    STAGE_NONE,
    MatchStage,
    build_schedule_facets,
    build_stage_group_options,
    build_stage_options,
    competition_stage_key,
    match_stage,
    match_stage_key,
    match_stage_of,
    parse_stage,
    stage_needs_groups,
    stage_query_filter,
)

pytestmark = [pytest.mark.unit, pytest.mark.backend]


def _m(round_key, group, n=1):
    return [{"tournament_round": round_key, "tournament_group": group, "match_date": "2026-12-10"} for _ in range(n)]


# The match-scraper strings for SB-1875, (round, group).
FEST = [
    *_m("group_stage", "GA Cup Qualifier · Group A", 3),
    *_m("group_stage", "GA Cup Qualifier · Group B", 3),
    *_m("group_stage", "Showcase · Group 2", 2),
    *_m("group_stage", "Showcase · Group 10", 2),
    *_m("round_of_16", "GA Cup Qualifier Bracket A"),
    *_m("quarterfinal", "GA Cup Qualifier Bracket A"),
    *_m("placement_final", "GA Cup Qualifier"),
    *_m("round_of_16", "AD · Cup Bracket A", 2),
    *_m("round_of_16", "AD · Cup Bracket B", 2),
    *_m("showcase", "AD · Cup Showcase", 2),
    *_m("showcase", "GA Cup Showcase Bracket A", 2),
    *_m("showcase", "Best of East/West", 2),
    *_m("showcase", "Showcase H2H", 2),
    *_m("consolation", "Showcase Consolation"),
    *_m("showcase", "Pro Player Pathway", 3),
    *_m("showcase", "Fest - Showcase", 1),  # legacy, cancelled
    *_m(None, None, 2),
]


# ---------------------------------------------------------------------------
# Derivation
# ---------------------------------------------------------------------------


class TestMatchStageOf:
    @pytest.mark.parametrize(
        ("round_key", "group", "key", "label", "sub", "competition"),
        [
            # A competition on every round, its trailing group / bracket inside it.
            ("group_stage", "GA Cup Qualifier · Group A", "ga_cup_qualifier", "GA Cup Qualifier", "Group A", True),
            ("round_of_16", "GA Cup Qualifier Bracket A", "ga_cup_qualifier", "GA Cup Qualifier", "Bracket A", True),
            ("placement_final", "GA Cup Qualifier", "ga_cup_qualifier", "GA Cup Qualifier", None, True),
            # A division token joins the name after it.
            ("round_of_16", "AD · Cup Bracket A", "ad_cup", "AD Cup", "Bracket A", True),
            ("final", "AD · Cup Bracket B", "ad_cup", "AD Cup", "Bracket B", True),
            # "Showcase" is not a suffix: AD Cup Showcase is its own stage.
            ("showcase", "AD · Cup Showcase", "ad_cup_showcase", "AD Cup Showcase", None, True),
            ("showcase", "GA Cup Showcase Bracket A", "ga_cup_showcase", "GA Cup Showcase", "Bracket A", True),
            ("showcase", "Best of East/West", "best_of_east_west", "Best of East/West", None, True),
            ("showcase", "Showcase H2H", "showcase_h2h", "Showcase H2H", None, True),
            ("consolation", "Showcase Consolation", "showcase_consolation", "Showcase Consolation", None, True),
            ("showcase", "Pro Player Pathway", "pro_player_pathway", "Pro Player Pathway", None, True),
            # The Showcase: re-sent groups and the legacy round are one stage.
            ("group_stage", "Showcase · Group 17", "showcase", "Showcase", "Group 17", True),
            ("showcase", "Fest - Showcase", "showcase", "Showcase", None, False),
            ("showcase", "HD · Showcase", "showcase", "Showcase", None, False),
            ("group_stage", "Showcase · ", "showcase", "Showcase", None, True),  # blank label, as the LIKE says
            # Pools are inside the round's own stage.
            ("group_stage", "HD · A", "group_stage", "Group Stage", "A", False),
            ("group_stage", "AD · 12", "group_stage", "Group Stage", "12", False),
            ("group_stage", "Bracket A", "group_stage", "Group Stage", "Bracket A", False),
            ("group_stage", "Group C", "group_stage", "Group Stage", "Group C", False),
            ("group_stage", "BU13 AD - A", "bu13_ad", "BU13 AD", "A", True),
            # No group, or a name that makes no key: the round, as stored.
            ("final", None, "final", "Final", None, False),
            ("group_stage", "  ", "group_stage", "Group Stage", None, False),
            ("group_stage", "2026 Cup · Group A", "group_stage", "Group Stage", "Group A", False),
            (" final ", None, " final ", " final ", None, False),
            # A round's name is never another round's stage.
            ("group_stage", "Final · Group A", "final_groups", "Final", "Group A", True),
            ("final", "Final · Group A", "final", "Final", "Group A", False),
            ("group_stage", "None · Group A", "none_groups", "None", "Group A", True),
        ],
    )
    def test_stage(self, round_key, group, key, label, sub, competition):
        assert match_stage_of(round_key, group) == MatchStage(key, label, sub, competition)

    @pytest.mark.parametrize("round_key", [None, ""])
    def test_no_round_is_no_stage(self, round_key):
        assert match_stage_of(round_key, "Showcase · Group 1") is None
        assert match_stage_key(round_key, None) is None

    def test_only_these_suffixes_are_a_group(self):
        # "Group Play" and "Bracket Finals" are names, not a group letter or number.
        assert match_stage_of("placement_final", "HD · Group Play").key == "hd_group_play"
        assert match_stage_of("final", "Bracket Finals").key == "bracket_finals"

    def test_only_the_showcase_forms_merge_into_showcase(self):
        merged = {
            match_stage_key(r, g) for r, g in [("group_stage", "Showcase · Group 3"), ("showcase", "Fest - Showcase")]
        }
        assert merged == {"showcase"}
        for round_key, group in [("showcase", "Showcase H2H"), ("consolation", "Showcase Consolation")]:
            assert match_stage_key(round_key, group) != "showcase"

    def test_each_match_carries_its_stage(self):
        assert match_stage({"tournament_round": "round_of_16", "tournament_group": "AD · Cup Bracket A"}) == {
            "stage_key": "ad_cup",
            "stage_label": "AD Cup",
            "stage_group": "Bracket A",
            "stage_competition": True,
        }
        assert match_stage({"tournament_round": None, "tournament_group": None}) == {
            "stage_key": None,
            "stage_label": None,
            "stage_group": None,
            "stage_competition": None,
        }


class TestCompetitionKey:
    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Showcase", "showcase"),
            ("GA Cup Qualifier", "ga_cup_qualifier"),
            ("Best of East/West", "best_of_east_west"),
            ("U-17 Cup / Pro", "u_17_cup_pro"),
            ("1st Cup", None),
            ("---", None),
            ("Final", "final_groups"),
            ("Group Stage", "group_stage_groups"),
            ("None", "none_groups"),
        ],
    )
    def test_slug(self, name, expected):
        slug = competition_stage_key(name)
        assert slug == expected
        if slug is not None:
            assert STAGE_KEY_PATTERN.match(slug) and len(slug) <= STAGE_KEY_MAX_LENGTH
            assert parse_stage(slug) == (slug, True)

    def test_a_long_name_is_held_to_a_valid_key(self):
        slug = competition_stage_key("Very " * 20 + "Long Cup")
        assert len(slug) <= STAGE_KEY_MAX_LENGTH and STAGE_KEY_PATTERN.match(slug)


# ---------------------------------------------------------------------------
# The stages facet
# ---------------------------------------------------------------------------


class TestStageFacet:
    def test_fest_stages_in_order_with_counts(self):
        stages, unstaged = build_stage_options(FEST)
        assert [(s["key"], s["label"], s["count"]) for s in stages] == [
            # Competitions with a group stage first.
            ("ga_cup_qualifier", "GA Cup Qualifier", 9),
            ("showcase", "Showcase", 5),
            # A knockout competition at its first round.
            ("ad_cup", "AD Cup", 4),
            # Competitions on the showcase round, by label.
            ("ad_cup_showcase", "AD Cup Showcase", 2),
            ("best_of_east_west", "Best of East/West", 2),
            ("ga_cup_showcase", "GA Cup Showcase", 2),
            ("pro_player_pathway", "Pro Player Pathway", 3),
            ("showcase_h2h", "Showcase H2H", 2),
            ("showcase_consolation", "Showcase Consolation", 1),
        ]
        assert unstaged == 2

    def test_a_bare_round_keeps_its_round_place(self):
        rows = [*_m("final", None), *_m("group_stage", "HD · A"), *_m("round_of_16", "AD · Cup Bracket A")]
        stages, _ = build_stage_options(rows)
        assert [s["key"] for s in stages] == ["group_stage", "ad_cup", "final"]

    def test_a_competition_comes_before_a_bare_round_at_the_same_round(self):
        rows = [*_m("group_stage", "HD · A"), *_m("group_stage", "Showcase · Group 1")]
        stages, _ = build_stage_options(rows)
        assert [s["key"] for s in stages] == ["showcase", "group_stage"]

    def test_legacy_showcase_alone_is_named_by_its_round(self):
        stages, _ = build_stage_options(_m("showcase", "Fest - Showcase", 3))
        assert stages == [{"key": "showcase", "label": "Showcase", "count": 3}]


# ---------------------------------------------------------------------------
# The stage= filter
# ---------------------------------------------------------------------------


def _selects(f, row):
    """Whether a StageFilter selects a row — the three clause kinds it builds."""
    rnd, grp = row["tournament_round"], row["tournament_group"]
    if f.null_round is None:  # STAGE_NONE
        return rnd is None or rnd == ""
    if rnd is None or rnd == "":
        return False
    if grp is None:
        return rnd == f.null_round
    if any(grp.startswith(p) for p in f.likes):
        return True
    return any(rnd == r and grp in groups for r, groups in f.pairs)


class TestStageQueryFilter:
    def test_every_facet_stage_selects_exactly_its_count(self):
        # The facet and the filter share one rule.
        stages, unstaged = build_stage_options(FEST)
        for stage in [*stages, {"key": STAGE_NONE, "count": unstaged}]:
            f = stage_query_filter(stage["key"], FEST)
            selected = [r for r in FEST if _selects(f, r)]
            assert len(selected) == stage["count"], stage["key"]
            if stage["key"] != STAGE_NONE:
                assert {match_stage_key(r["tournament_round"], r["tournament_group"]) for r in selected} == {
                    stage["key"]
                }

    def test_a_namespace_is_a_like_and_other_groups_exact(self):
        f = stage_query_filter("ga_cup_qualifier", FEST)
        assert f.likes == ("GA Cup Qualifier · ",)
        assert f.pairs == (
            ("placement_final", ("GA Cup Qualifier",)),
            ("quarterfinal", ("GA Cup Qualifier Bracket A",)),
            ("round_of_16", ("GA Cup Qualifier Bracket A",)),
        )
        assert f.either == (
            'and(tournament_round.not.is.null,tournament_round.neq."",'
            'tournament_group.like."GA Cup Qualifier · %"),'
            'and(tournament_round.eq."placement_final",tournament_group.in.("GA Cup Qualifier")),'
            'and(tournament_round.eq."quarterfinal",tournament_group.in.("GA Cup Qualifier Bracket A")),'
            'and(tournament_round.eq."round_of_16",tournament_group.in.("GA Cup Qualifier Bracket A")),'
            "and(tournament_round.eq.ga_cup_qualifier,tournament_group.is.null)"
        )

    def test_a_division_pool_is_never_a_like(self):
        # "AD · " also starts the AD Cup's brackets.
        rows = [*_m("group_stage", "AD · A"), *_m("round_of_16", "AD · Cup Bracket A")]
        assert stage_query_filter("group_stage", rows).likes == ()
        assert stage_query_filter("ad_cup", rows).pairs == (("round_of_16", ("AD · Cup Bracket A",)),)

    def test_a_round_dependent_namespace_is_matched_exactly(self):
        # "Final · …" is final on the final round and final_groups elsewhere.
        rows = [*_m("group_stage", "Final · Group A"), *_m("final", "Final · Group B")]
        assert stage_query_filter("final_groups", rows).likes == ()
        assert stage_query_filter("final", rows).pairs == (("final", ("Final · Group B",)),)

    def test_none_is_no_round(self):
        assert stage_query_filter(STAGE_NONE, FEST).either == 'tournament_round.is.null,tournament_round.eq.""'

    def test_an_unknown_key_takes_only_its_own_round(self):
        # Never user text in the or=: only the validated key, as a round.
        assert stage_query_filter("nope", FEST).either == "and(tournament_round.eq.nope,tournament_group.is.null)"

    def test_stored_names_are_escaped_for_like_and_postgrest(self):
        rows = _m("group_stage", 'A_b%"c\\d · Group 1')
        (key,) = {match_stage_key(r["tournament_round"], r["tournament_group"]) for r in rows}
        assert 'tournament_group.like."A\\\\_b\\\\%\\"c\\\\\\\\d · %"' in stage_query_filter(key, rows).either

    def test_a_star_is_matched_exactly_not_as_a_wildcard(self):
        # PostgREST reads * in a LIKE pattern as %.
        f = stage_query_filter("cup", _m("group_stage", "Cup* · Group 1"))
        assert f.likes == ()
        assert 'tournament_group.in.("Cup* · Group 1")' in f.either

    @pytest.mark.parametrize(
        ("stage", "expected"),
        [
            ("group_stage", True),
            ("showcase", True),
            ("final", True),
            ("ad_cup", True),
            (STAGE_NONE, False),
            (None, False),
        ],
    )
    def test_every_stage_but_none_reads_the_groups(self, stage, expected):
        assert stage_needs_groups(stage) is expected


# ---------------------------------------------------------------------------
# The Group control
# ---------------------------------------------------------------------------


class TestStageGroups:
    def test_groups_and_brackets_with_short_labels_by_round(self):
        out = build_stage_group_options(FEST)
        assert [(o["stage"], o["label"], o["round"], o["matches"]) for o in out] == [
            ("ga_cup_qualifier", "Group A", "group_stage", 3),
            ("ga_cup_qualifier", "Group B", "group_stage", 3),
            ("showcase", "Group 2", "group_stage", 2),
            ("showcase", "Group 10", "group_stage", 2),
            ("ad_cup", "Bracket A", "round_of_16", 2),
            ("ad_cup", "Bracket B", "round_of_16", 2),
            # On two rounds: sent without a round.
            ("ga_cup_qualifier", "Bracket A", None, 2),
            ("ga_cup_showcase", "Bracket A", "showcase", 2),
        ]

    def test_a_group_that_is_its_whole_stage_is_not_offered(self):
        keys = {o["key"] for o in build_stage_group_options(FEST)}
        assert not keys & {"Pro Player Pathway", "GA Cup Qualifier", "Fest - Showcase", "Showcase H2H"}

    def test_a_side_pool_keeps_its_division(self):
        (opt,) = build_stage_group_options(_m("group_stage", "HD · A", 4))
        assert opt == {
            "key": "HD · A",
            "division": "HD",
            "label": "A",
            "stage": "group_stage",
            "round": "group_stage",
            "matches": 4,
        }

    def test_schedule_facets_carry_every_rounds_groups(self):
        out = build_schedule_facets(FEST, [], [], today="2026-12-10")
        assert {o["stage"] for o in out["groups"]} == {"ga_cup_qualifier", "showcase", "ad_cup", "ga_cup_showcase"}

    def test_without_rows_the_groups_are_left_to_the_facet_function(self):
        assert "groups" not in build_schedule_facets(None, [], [], today="2026-12-10")


def test_round_sequence_has_no_competition_key():
    # A derived competition key is never a round key, except the Showcase merge.
    for round_key in ROUND_SEQUENCE:
        name = round_key.replace("_", " ").title()
        assert match_stage_key("round_of_16", f"{name} · Group A") in {f"{round_key}_groups", "showcase", "round_of_16"}
