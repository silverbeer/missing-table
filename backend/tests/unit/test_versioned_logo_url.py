"""A replaced crest gets a new URL, so caches cannot serve the old one (SB-1898)."""

import pytest

from dao.club_dao import LOGO_HOSTED, classify_logo, club_logo_prefix, versioned_url

pytestmark = [pytest.mark.unit, pytest.mark.backend]

PREFIX = club_logo_prefix("https://proj.supabase.co")


def test_drops_storages_bare_question_mark():
    assert versioned_url(f"{PREFIX}300.png?", 1796000000) == f"{PREFIX}300.png?v=1796000000"


def test_replaces_an_earlier_version():
    assert versioned_url(f"{PREFIX}300.png?v=1", 2) == f"{PREFIX}300.png?v=2"


def test_a_url_without_a_query():
    assert versioned_url(f"{PREFIX}9.jpg", 5) == f"{PREFIX}9.jpg?v=5"


def test_each_upload_is_a_different_url():
    assert versioned_url(f"{PREFIX}300.png?", 1) != versioned_url(f"{PREFIX}300.png?", 2)


def test_a_versioned_crest_is_still_hosted():
    assert classify_logo(versioned_url(f"{PREFIX}300.png?", 7), PREFIX) == LOGO_HOSTED
