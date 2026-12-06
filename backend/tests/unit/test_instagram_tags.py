"""Instagram handles and hashtags (SB-2037): validation, the resolver's
inheritance and order, the mentions switch, and the rule that a player's
handle never reaches a caption."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api import instagram_tags as tags_api
from auth import require_admin
from models.instagram import InstagramTagsUpdate, normalize_handle, normalize_hashtags
from notifications import instagram_posts
from services import instagram_tags
from services.instagram_tags import MT_HASHTAGS, PostTags, Side, caption_lines, resolve_post_tags

pytestmark = [pytest.mark.unit, pytest.mark.backend]

MT = list(MT_HASHTAGS)


# ── validation ─────────────────────────────────────────────────────────────


class TestHandle:
    @pytest.mark.parametrize(
        ("raw", "stored"),
        [("ifa.academy", "ifa.academy"), ("@IFA_U17", "IFA_U17"), ("  @fcdelco ", "fcdelco"), ("a" * 30, "a" * 30)],
    )
    def test_accepts_and_strips_the_at(self, raw, stored):
        assert normalize_handle(raw) == stored

    @pytest.mark.parametrize("raw", ["", "  ", "@", None])
    def test_blank_clears(self, raw):
        assert normalize_handle(raw) is None

    @pytest.mark.parametrize("raw", ["a" * 31, "ifa academy", "ifa-academy", "ifa!", "@@ifa"])
    def test_rejects(self, raw):
        with pytest.raises(ValueError):
            normalize_handle(raw)


class TestHashtags:
    def test_strips_the_hash_and_splits_a_string(self):
        assert normalize_hashtags("#ifanewengland, MLSNext  #u17") == ["ifanewengland", "MLSNext", "u17"]

    def test_dedupes_case_insensitively_keeping_the_first_spelling(self):
        assert normalize_hashtags(["MLSNext", "#mlsnext", "MLSNEXT", "fest"]) == ["MLSNext", "fest"]

    def test_none_stays_none_and_empty_clears(self):
        assert normalize_hashtags(None) is None
        assert normalize_hashtags([]) == []
        assert normalize_hashtags("") == []

    @pytest.mark.parametrize("raw", [["mls-next"], ["mls.next"], ["#"] + ["ok", "no way"]])
    def test_rejects(self, raw):
        with pytest.raises(ValueError):
            normalize_hashtags(raw)

    def test_caps_per_entity(self):
        with pytest.raises(ValueError):
            normalize_hashtags([f"t{i}" for i in range(11)])


class TestUpdateModel:
    def test_only_sent_fields_change(self):
        assert InstagramTagsUpdate.model_validate({"instagram_hashtags": "#a,b"}).changes() == {
            "instagram_hashtags": ["a", "b"]
        }

    def test_null_clears(self):
        assert InstagramTagsUpdate.model_validate({"instagram_handle": None}).changes() == {"instagram_handle": None}

    def test_bad_handle_is_a_validation_error(self):
        with pytest.raises(ValidationError):
            InstagramTagsUpdate.model_validate({"instagram_handle": "not a handle"})


# ── the resolver ───────────────────────────────────────────────────────────

FEST = {"id": 9, "instagram_handle": "mlsnext", "instagram_hashtags": ["mlsnextfest"]}
HG = {"id": 1, "instagram_hashtags": ["mlsnext", "homegrown"]}
IFA = {"id": 1, "instagram_handle": "ifanewengland", "instagram_hashtags": ["ifanewengland"]}
DELCO = {"id": 2, "instagram_handle": "fcdelco", "instagram_hashtags": ["fcdelco"]}


def team(**over):
    return {"id": 10, "club_id": 1, "league_id": 1, "instagram_handle": None, "instagram_hashtags": None, **over}


class TestInheritance:
    def test_a_team_without_a_handle_falls_back_to_its_club(self):
        tags = resolve_post_tags(None, [Side(team=team(), club=DELCO)])
        assert tags.mentions == ["fcdelco"]

    def test_a_team_handle_replaces_its_club(self):
        tags = resolve_post_tags(None, [Side(team=team(instagram_handle="fcdelco_u17"), club=DELCO)])
        assert tags.mentions == ["fcdelco_u17"]

    def test_team_hashtags_add_to_the_club(self):
        tags = resolve_post_tags(None, [Side(team=team(instagram_hashtags=["delcou17"]), club=DELCO)])
        assert tags.hashtags == ["fcdelco", "delcou17", *MT]

    def test_no_club_no_team_tags_is_just_mt(self):
        assert resolve_post_tags(None, [Side(team=team())]) == PostTags(hashtags=MT, mentions=[])


class TestOrder:
    def test_tournament_league_club_team_then_mt(self):
        home = Side(team=team(instagram_hashtags=["ifau15"]), club=IFA, league=HG)
        away = Side(team=team(id=11, club_id=2), club=DELCO, league=HG)
        tags = resolve_post_tags(FEST, [home, away])
        assert tags.hashtags == ["mlsnextfest", "mlsnext", "homegrown", "ifanewengland", "fcdelco", "ifau15", *MT]
        assert tags.mentions == ["mlsnext", "ifanewengland", "fcdelco"]

    def test_duplicates_dropped_case_insensitively(self):
        club = {**IFA, "instagram_hashtags": ["MLSNEXT", "IFANewEngland", "MissingTable"]}
        tags = resolve_post_tags(None, [Side(team=team(), club=club, league=HG)])
        assert tags.hashtags == ["mlsnext", "homegrown", "IFANewEngland", *MT]

    def test_capped_and_mt_tags_kept(self):
        club = {"id": 1, "instagram_hashtags": [f"c{i}" for i in range(10)]}
        tags = resolve_post_tags(FEST, [Side(team=team(), club=club)])
        assert len(tags.hashtags) == instagram_tags.MAX_CAPTION_HASHTAGS
        assert tags.hashtags[0] == "mlsnextfest" and tags.hashtags[-len(MT) :] == MT


# ── the mentions switch ────────────────────────────────────────────────────

TAGS = PostTags(hashtags=["mlsnextfest", *MT], mentions=["ifanewengland"])
FINAL = {"id": 501, "home_team_name": "IFA", "away_team_name": "Oakwood SC", "home_score": 3, "away_score": 1}


class TestMentionsSwitch:
    def test_off_by_default(self, monkeypatch):
        monkeypatch.delenv("INSTAGRAM_MENTIONS_ENABLED", raising=False)
        assert not instagram_tags.mentions_enabled()

    def test_off_hashtags_only(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_MENTIONS_ENABLED", "false")
        caption = instagram_posts.build_caption(FINAL, TAGS)
        assert caption.endswith("#mlsnextfest #missingtable")
        assert "@" not in caption

    def test_on_mentions_then_hashtags(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_MENTIONS_ENABLED", "true")
        caption = instagram_posts.build_caption(FINAL, TAGS)
        assert caption.splitlines()[-2:] == ["@ifanewengland", "#mlsnextfest #missingtable"]

    def test_no_tags_leaves_the_caption_as_before(self):
        assert instagram_posts.build_caption(FINAL, None) == instagram_posts.build_caption(FINAL)
        assert "#" not in instagram_posts.build_caption(FINAL)

    def test_caption_lines_explicit(self):
        assert caption_lines(TAGS, mentions_on=False) == ["#mlsnextfest #missingtable"]
        assert caption_lines(PostTags(), mentions_on=True) == []


# ── the loader, and the rule about players ─────────────────────────────────


class FakeQuery:
    def __init__(self, db, table):
        self.db, self.table, self.ids = db, table, None

    def select(self, columns):
        self.db.calls.append((self.table, columns))
        return self

    def in_(self, col, ids):
        self.ids = set(ids)
        return self

    def execute(self):
        rows = [r for r in self.db.rows.get(self.table, []) if self.ids is None or r["id"] in self.ids]
        return type("R", (), {"data": rows})()


class FakeDb:
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def table(self, name):
        return FakeQuery(self, name)


DB_ROWS = {
    "teams": [team(id=10, club_id=1, league_id=1), team(id=11, club_id=2, league_id=1, instagram_handle="delco_u15")],
    "clubs": [IFA, DELCO],
    "leagues": [HG],
    "tournaments": [FEST],
    # A player's profile. Must never be read.
    "user_profiles": [{"id": 1, "instagram_handle": "kid_striker"}],
}
MATCH = {"id": 501, "home_team_id": 10, "away_team_id": 11, "tournament_id": 9}


class TestLoader:
    def test_loads_both_sides_and_the_tournament(self):
        tags = instagram_tags.load_match_tags(FakeDb(DB_ROWS), MATCH)
        assert tags.hashtags == ["mlsnextfest", "mlsnext", "homegrown", "ifanewengland", "fcdelco", *MT]
        assert tags.mentions == ["mlsnext", "ifanewengland", "delco_u15"]

    def test_never_reads_player_handles(self):
        db = FakeDb(DB_ROWS)
        tags = instagram_tags.load_match_tags(db, MATCH)
        tables = {t for t, _ in db.calls}
        assert tables <= instagram_tags.TAG_TABLES
        assert "user_profiles" not in tables
        assert all("*" not in cols for _, cols in db.calls)
        assert "kid_striker" not in tags.mentions + tags.hashtags

    def test_refuses_any_other_table(self):
        with pytest.raises(ValueError):
            instagram_tags._rows(FakeDb(DB_ROWS), "user_profiles", "instagram_handle", {1})

    def test_a_match_outside_a_tournament(self):
        tags = instagram_tags.load_match_tags(FakeDb(DB_ROWS), {**MATCH, "tournament_id": None})
        assert tags.hashtags[0] == "mlsnext"


# ── the admin endpoint ─────────────────────────────────────────────────────


class FakeWriteQuery(FakeQuery):
    def eq(self, col, value):
        self.ids = {value}
        return self

    def limit(self, n):
        return self

    def update(self, changes):
        self.db.updates.append((self.table, changes))
        self.changes = changes
        return self

    def execute(self):
        if getattr(self, "changes", None) is not None:
            for r in self.db.rows.get(self.table, []):
                if r["id"] in self.ids:
                    r.update(self.changes)
            return type("R", (), {"data": []})()
        return super().execute()


class FakeWriteDb(FakeDb):
    def __init__(self, rows):
        super().__init__(rows)
        self.updates = []

    def table(self, name):
        return FakeWriteQuery(self, name)


@pytest.fixture
def admin_api(monkeypatch):
    db = FakeWriteDb(
        {
            "clubs": [{"id": 1, "name": "IFA", "instagram_handle": None, "instagram_hashtags": None}],
            "teams": [
                {"id": 10, "name": "IFA U15", "club_id": 1, "instagram_handle": None, "instagram_hashtags": None}
            ],
            "leagues": [{"id": 1, "name": "Homegrown", "instagram_hashtags": None}],
        }
    )
    monkeypatch.setattr(tags_api, "_client", lambda: db)
    monkeypatch.setattr(tags_api, "clear_cache", lambda pattern: None)
    app = FastAPI()
    app.include_router(tags_api.router)
    app.dependency_overrides[require_admin] = lambda: {"user_id": "admin", "role": "admin"}
    return TestClient(app), db, app


class TestAdminEndpoint:
    def test_sets_only_the_instagram_fields(self, admin_api):
        client, db, _ = admin_api
        r = client.patch("/api/admin/clubs/1/instagram", json={"instagram_handle": "@ifanewengland"})
        assert r.status_code == 200
        assert r.json()["instagram_handle"] == "ifanewengland"
        assert db.updates == [("clubs", {"instagram_handle": "ifanewengland"})]

    def test_team_read_shows_the_club_it_falls_back_to(self, admin_api):
        client, db, _ = admin_api
        client.patch("/api/admin/clubs/1/instagram", json={"instagram_handle": "ifanewengland"})
        body = client.get("/api/admin/teams/10/instagram").json()
        assert body["instagram_handle"] is None
        assert body["club"]["instagram_handle"] == "ifanewengland"

    def test_league_takes_hashtags_not_a_handle(self, admin_api):
        client, _, _ = admin_api
        assert client.patch("/api/admin/leagues/1/instagram", json={"instagram_handle": "mlsnext"}).status_code == 422
        r = client.patch("/api/admin/leagues/1/instagram", json={"instagram_hashtags": ["#mlsnext"]})
        assert r.status_code == 200 and r.json()["instagram_hashtags"] == ["mlsnext"]

    def test_bad_values_are_422_with_a_reason(self, admin_api):
        client, db, _ = admin_api
        r = client.patch("/api/admin/clubs/1/instagram", json={"instagram_hashtags": ["mls-next"]})
        assert r.status_code == 422 and "letters, digits" in r.json()["detail"]
        assert client.patch("/api/admin/clubs/1/instagram", json={}).status_code == 422
        assert db.updates == []

    def test_unknown_kind_and_id(self, admin_api):
        client, _, _ = admin_api
        assert client.patch("/api/admin/user_profiles/1/instagram", json={"instagram_handle": "x"}).status_code == 422
        assert client.patch("/api/admin/clubs/99/instagram", json={"instagram_handle": "x"}).status_code == 404

    def test_admin_only(self, admin_api):
        client, db, app = admin_api
        app.dependency_overrides.clear()
        assert client.patch("/api/admin/clubs/1/instagram", json={"instagram_handle": "x"}).status_code in (401, 403)
        assert db.updates == []


# ── the poster uses them ───────────────────────────────────────────────────


async def test_final_post_caption_carries_the_approved_hashtags(monkeypatch):
    from tests.unit import test_instagram_posts as tp

    published = []
    monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", tp.TOKEN)
    monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
    monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", "tom")
    monkeypatch.setenv("CARD_RENDERER_URL", "http://renderer:8090")
    monkeypatch.delenv("INSTAGRAM_MENTIONS_ENABLED", raising=False)
    cache = tp.FakeCache()
    monkeypatch.setattr(tp.share_cards, "get_cache", lambda: cache)
    monkeypatch.setattr(tp.share_cards, "get_match", lambda match_id: tp.FEST_MATCH)
    monkeypatch.setattr(tp.share_cards, "stash_public_card", lambda jpeg: "https://x/api/share-cards/public/a.jpg")

    async def fake_render(base, payload):
        return tp._png()

    async def fake_publish(self, image_url, caption=None, kind="feed", *, reserve=0):
        published.append(caption)
        return "media-1"

    monkeypatch.setattr(tp.share_cards, "render_png", fake_render)
    monkeypatch.setattr(tp.InstagramClient, "publish_image", fake_publish)
    monkeypatch.setattr(instagram_posts, "match_tags", lambda match: TAGS)

    await instagram_posts.publish_final(501, "user-token", TAGS.hashtags)
    (caption,) = published
    assert caption.endswith("#mlsnextfest #missingtable")
    assert "@ifanewengland" not in caption
