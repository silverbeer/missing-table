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
    *_m("group_stage", "HD · A", 2),  # a side's pool
    *_m("round_of_16", "HD · Bracket A", 1),  # a side's bracket on a round stage
    *_m("placement_final", "HD · Group Play", 1),  # SB-1749 legacy side label
    *_m(None, None, 2),
]

# SB-1749 legacy side labels: on their round they stay in the round's stage.
LEGACY_SIDE_LABELS = [
    ("showcase", "HD · Showcase"),
    ("showcase", "AD · Showcase"),
    ("placement_final", "HD · Group Play"),
    ("consolation", "HD · Group Play"),
    ("placement_final", "AD · Group Play"),
]


# ---------------------------------------------------------------------------
# Derivation
# ---------------------------------------------------------------------------


class TestMatchStageOf:
    @pytest.mark.parametrize(
        ("round_key", "group", "key", "label", "sub", "competition"),
        [
            # Group stage: only a namespace that is not a side is a competition.
            ("group_stage", "GA Cup Qualifier · Group A", "ga_cup_qualifier", "GA Cup Qualifier", "Group A", True),
            ("group_stage", "Showcase · Group 17", "showcase", "Showcase", "Group 17", True),
            # A blank label, as the LIKE says; still offered by its key.
            ("group_stage", "Showcase · ", "showcase", "Showcase", "Showcase · ", True),
            ("group_stage", "Final · Group A", "final_groups", "Final", "Group A", True),
            ("group_stage", "None · Group A", "none_groups", "None", "Group A", True),
            ("group_stage", "2026 Cup · Group A", "group_stage", "Group Stage", "Group A", False),
            # ... every other group-stage group is a pool, whatever its shape.
            ("group_stage", "HD · A", "group_stage", "Group Stage", "A", False),
            ("group_stage", "AD · 12", "group_stage", "Group Stage", "12", False),
            ("group_stage", "Bracket A", "group_stage", "Group Stage", "Bracket A", False),
            ("group_stage", "Pool A", "group_stage", "Group Stage", "Pool A", False),
            ("group_stage", "Group A1", "group_stage", "Group Stage", "Group A1", False),
            ("group_stage", "Flight 1", "group_stage", "Group Stage", "Flight 1", False),
            ("group_stage", "group a", "group_stage", "Group Stage", "group a", False),
            ("group_stage", "BU13 AD - A", "group_stage", "Group Stage", "BU13 AD - A", False),
            ("group_stage", "MLS Next", "group_stage", "Group Stage", "MLS Next", False),
            ("group_stage", "  ", "group_stage", "Group Stage", None, False),
            # Other rounds: the stored competition, its trailing bracket inside it.
            ("round_of_16", "GA Cup Qualifier Bracket A", "ga_cup_qualifier", "GA Cup Qualifier", "Bracket A", True),
            ("placement_final", "GA Cup Qualifier", "ga_cup_qualifier", "GA Cup Qualifier", None, True),
            ("round_of_16", "AD · Cup Bracket A", "ad_cup", "AD Cup", "Bracket A", True),
            ("final", "AD · Cup Bracket B", "ad_cup", "AD Cup", "Bracket B", True),
            ("showcase", "AD · Cup Showcase", "ad_cup_showcase", "AD Cup Showcase", None, True),
            ("showcase", "GA Cup Showcase Bracket A", "ga_cup_showcase", "GA Cup Showcase", "Bracket A", True),
            ("showcase", "Best of East/West", "best_of_east_west", "Best of East/West", None, True),
            ("showcase", "Showcase H2H", "showcase_h2h", "Showcase H2H", None, True),
            ("consolation", "Showcase Consolation", "showcase_consolation", "Showcase Consolation", None, True),
            ("showcase", "Pro Player Pathway", "pro_player_pathway", "Pro Player Pathway", None, True),
            ("semifinal", "Championship", "championship", "Championship", None, True),
            ("semifinal", "Final", "final_groups", "Final", None, True),
            # ... unless it is the round's own label, or just a bracket.
            ("showcase", "Fest - Showcase", "showcase", "Showcase", None, False),
            ("final", "Final", "final", "Final", None, False),
            ("final", "Bracket A", "final", "Final", "Bracket A", False),
            # A side's bracket keeps its side as its label.
            ("round_of_16", "HD · Bracket A", "round_of_16", "Round of 16", "HD · Bracket A", False),
            ("round_of_16", "AD · A", "round_of_16", "Round of 16", "AD · A", False),
            # The writer stores no other namespace off the group stage.
            ("final", "Final · Group A", "final", "Final", "Final · Group A", False),
            # No group: the round, as stored.
            ("final", None, "final", "Final", None, False),
            (" final ", None, " final ", " final ", None, False),
        ],
    )
    def test_stage(self, round_key, group, key, label, sub, competition):
        assert match_stage_of(round_key, group) == MatchStage(key, label, sub, competition)

    @pytest.mark.parametrize(("round_key", "group"), LEGACY_SIDE_LABELS)
    def test_a_legacy_side_label_stays_in_its_round(self, round_key, group):
        assert match_stage_of(round_key, group) == MatchStage(
            round_key, match_stage_of(round_key, None).label, None, False
        )

    def test_the_legacy_side_words_are_pinned(self):
        from dao.tournament_filters import LEGACY_SIDE_WORDS

        assert frozenset({"Showcase", "Group", "Bracket"}) == LEGACY_SIDE_WORDS

    @pytest.mark.parametrize("round_key", [None, "", "  "])
    def test_no_round_is_no_stage(self, round_key):
        assert match_stage_of(round_key, "Showcase · Group 1") is None
        assert match_stage_key(round_key, None) is None

    def test_only_these_suffixes_are_a_group(self):
        # "Bracket Finals" is a name, not a bracket letter or number.
        assert match_stage_of("final", "Bracket Finals").key == "bracket_finals"
        assert match_stage_of("final", "Cup Group Play").group is None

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
            # A bare round after the competitions of that round.
            ("group_stage", "Group Stage", 2),
            # A knockout competition at its first round.
            ("ad_cup", "AD Cup", 4),
            ("round_of_16", "Round of 16", 1),
            # Competitions on the showcase round, by label.
            ("ad_cup_showcase", "AD Cup Showcase", 2),
            ("best_of_east_west", "Best of East/West", 2),
            ("ga_cup_showcase", "GA Cup Showcase", 2),
            ("pro_player_pathway", "Pro Player Pathway", 3),
            ("showcase_h2h", "Showcase H2H", 2),
            ("showcase_consolation", "Showcase Consolation", 1),
            # The legacy "HD · Group Play" stays in its round's stage.
            ("placement_final", "Placement Final", 1),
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
    """Whether a StageFilter selects a row — the clause kinds it builds."""
    rnd, grp = row["tournament_round"], row["tournament_group"]
    if f.own_round is None:  # STAGE_NONE
        return rnd is None or not rnd.strip()
    if rnd == f.own_round and (
        grp is None or (not any(grp.startswith(p) for p in f.own_exclude_prefixes) and grp not in f.own_exclude_groups)
    ):
        return True
    if rnd == "group_stage" and grp is not None and any(grp.startswith(p) for p in f.likes):
        return True
    return any(rnd == r and grp in groups for r, groups in f.pairs)


def _big_fest():
    """One age group of the Fest at full size: ~2,200 rows, 75 Showcase groups."""
    rows = []
    for n in range(1, 76):
        rows += _m("group_stage", f"Showcase · Group {n}", 28)
    for side in ("HD", "AD"):
        for pool in "ABCDEFGHIJKLMNOP":
            rows += _m("group_stage", f"{side} · {pool}", 1)
    return rows + FEST


class TestStageQueryFilter:
    @pytest.mark.parametrize("rows", [FEST, _big_fest()], ids=["fest", "big"])
    def test_every_facet_stage_selects_exactly_its_count(self, rows):
        # The facet and the filter share one rule.
        stages, unstaged = build_stage_options(rows)
        for stage in [*stages, {"key": STAGE_NONE, "count": unstaged}]:
            f = stage_query_filter(stage["key"], rows)
            selected = [r for r in rows if _selects(f, r)]
            assert len(selected) == stage["count"], stage["key"]
            if stage["key"] != STAGE_NONE:
                assert {match_stage_key(r["tournament_round"], r["tournament_group"]) for r in selected} == {
                    stage["key"]
                }

    def test_the_filter_stays_short_for_a_whole_fest_scope(self):
        # Pools are never listed: only competitions, so the URL is bounded.
        rows = _big_fest()
        assert len(rows) > 2_100
        stages, _ = build_stage_options(rows)
        for stage in stages:
            assert len(stage_query_filter(stage["key"], rows).either) < 600, stage["key"]

    def test_a_competition_is_a_group_stage_like_plus_its_exact_groups(self):
        f = stage_query_filter("ga_cup_qualifier", FEST)
        assert f.likes == ("GA Cup Qualifier · ",)
        assert f.either == (
            "tournament_round.eq.ga_cup_qualifier,"
            'and(tournament_round.eq.group_stage,tournament_group.like."GA Cup Qualifier · %"),'
            'and(tournament_round.eq."placement_final",tournament_group.in.("GA Cup Qualifier")),'
            'and(tournament_round.eq."quarterfinal",tournament_group.in.("GA Cup Qualifier Bracket A")),'
            'and(tournament_round.eq."round_of_16",tournament_group.in.("GA Cup Qualifier Bracket A"))'
        )

    def test_a_round_stage_leaves_out_only_its_competitions(self):
        f = stage_query_filter("round_of_16", FEST)
        assert f.either == (
            "and(tournament_round.eq.round_of_16,or(tournament_group.is.null,tournament_group.not.in."
            '("AD · Cup Bracket A","AD · Cup Bracket B","GA Cup Qualifier Bracket A")))'
        )
        f = stage_query_filter("group_stage", FEST)
        assert f.either == (
            "and(tournament_round.eq.group_stage,or(tournament_group.is.null,and("
            'tournament_group.not.like."GA Cup Qualifier · %",tournament_group.not.like."Showcase · %")))'
        )

    def test_the_showcase_takes_its_round_and_its_groups(self):
        f = stage_query_filter("showcase", FEST)
        assert f.likes == ("Showcase · ",)
        assert f.own_exclude_groups == (
            "AD · Cup Showcase",
            "Best of East/West",
            "GA Cup Showcase Bracket A",
            "Pro Player Pathway",
            "Showcase H2H",
        )

    def test_a_round_outside_the_sequence_is_its_own_stage(self):
        # Review finding 8: a namespace whose event suffix is a stored round.
        rows = [*_m("playoff", "Fest - Playoff · Group A"), *_m("group_stage", "Fest - Playoff · Group B")]
        stages, _ = build_stage_options(rows)
        assert {s["key"]: s["count"] for s in stages} == {"fest_playoff": 1, "playoff": 1}
        for stage in stages:
            f = stage_query_filter(stage["key"], rows)
            assert sum(_selects(f, r) for r in rows) == 1

    def test_none_is_no_round(self):
        # Null, empty or whitespace only: the blank rounds the facet counts unstaged.
        assert stage_query_filter(STAGE_NONE, FEST).either == (
            'tournament_round.is.null,tournament_round.match."^[[:space:]]*$"'
        )

    def test_an_unknown_key_is_only_a_round(self):
        # Never user text in the or=: only the validated key, as a round.
        assert stage_query_filter("nope", FEST).either == "tournament_round.eq.nope"

    def test_stored_names_are_escaped_for_like_and_postgrest(self):
        rows = _m("group_stage", 'A_b%"c\\d · Group 1')
        (key,) = {match_stage_key(r["tournament_round"], r["tournament_group"]) for r in rows}
        assert 'tournament_group.like."A\\\\_b\\\\%\\"c\\\\\\\\d · %"' in stage_query_filter(key, rows).either

    def test_a_star_is_matched_exactly_not_as_a_wildcard(self):
        # PostgREST reads * in a LIKE pattern as %.
        rows = _m("group_stage", "Cup* · Group 1")
        f = stage_query_filter("cup", rows)
        assert f.likes == ()
        assert 'tournament_group.in.("Cup* · Group 1")' in f.either
        assert 'tournament_group.not.in.("Cup* · Group 1")' in stage_query_filter("group_stage", rows).either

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
            ("group_stage", "A", "group_stage", 2),
            ("showcase", "Group 2", "group_stage", 2),
            ("showcase", "Group 10", "group_stage", 2),
            ("ad_cup", "Bracket A", "round_of_16", 2),
            ("ad_cup", "Bracket B", "round_of_16", 2),
            # A side's bracket keeps its side.
            ("round_of_16", "HD · Bracket A", "round_of_16", 1),
            # On two rounds: sent without a round.
            ("ga_cup_qualifier", "Bracket A", None, 2),
            ("ga_cup_showcase", "Bracket A", "showcase", 2),
        ]

    def test_a_group_that_is_its_whole_stage_is_not_offered(self):
        keys = {o["key"] for o in build_stage_group_options(FEST)}
        assert not keys & {
            "Pro Player Pathway",
            "GA Cup Qualifier",
            "Fest - Showcase",
            "Showcase H2H",
            "HD · Group Play",
        }

    def test_any_group_stage_pool_is_offered(self):
        rows = [*_m("group_stage", "Pool A"), *_m("group_stage", "Flight 1"), *_m("group_stage", "BU13 AD - A")]
        out = build_stage_group_options(rows)
        assert [(o["key"], o["stage"]) for o in out] == [
            ("BU13 AD - A", "group_stage"),
            ("Flight 1", "group_stage"),
            ("Pool A", "group_stage"),
        ]

    def test_one_option_per_stage_and_group(self):
        # "Final · Group A" is final_groups on the group stage and final on the final.
        rows = [*_m("group_stage", "Final · Group A", 2), *_m("final", "Final · Group A")]
        out = build_stage_group_options(rows)
        assert [(o["key"], o["stage"], o["round"], o["matches"]) for o in out] == [
            ("Final · Group A", "final_groups", "group_stage", 2),
            ("Final · Group A", "final", "final", 1),
        ]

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
        assert {o["stage"] for o in out["groups"]} == {
            "ga_cup_qualifier",
            "showcase",
            "group_stage",
            "ad_cup",
            "round_of_16",
            "ga_cup_showcase",
        }

    def test_without_rows_the_groups_are_left_to_the_facet_function(self):
        assert "groups" not in build_schedule_facets(None, [], [], today="2026-12-10")


def test_no_competition_key_is_a_round_key():
    # A derived competition key is never a round key, except the Showcase merge.
    for round_key in ROUND_SEQUENCE:
        name = round_key.replace("_", " ").title()
        for found in (
            match_stage_of("group_stage", f"{name} · Group A"),
            match_stage_of("wildcard", f"{name} Bracket A"),
        ):
            assert not found.competition or found.key not in set(ROUND_SEQUENCE) - {"showcase"}
