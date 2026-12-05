"""
Unit tests for the OAuth-client guard's pure logic (SB-1970).

The psycopg fetch runs in the scheduled Migration Drift Guard job against prod,
not here. Loaded by file path, as test_migration_drift.py loads its script.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check_oauth_guard.py"
_spec = importlib.util.spec_from_file_location("check_oauth_guard", _SCRIPT)
guard = importlib.util.module_from_spec(_spec)
sys.modules["check_oauth_guard"] = guard
_spec.loader.exec_module(guard)

T = guard.TableState

pytestmark = pytest.mark.unit


def test_every_table_guarded_is_ok():
    report = guard.find_gaps([T("public.matches", rls=True, has_policy=True), T("storage.objects", True, True)])

    assert report.ok
    assert "✓ all 2 tables" in guard.render_report("prod", report, 2)


def test_a_new_table_without_the_policy_fails():
    report = guard.find_gaps([T("public.matches", True, True), T("public.new_thing", True, False)])

    assert not report.ok
    assert report.missing == ["public.new_thing"]
    assert "public.new_thing" in guard.render_report("prod", report, 2)


def test_a_table_with_rls_off_fails_even_with_no_policy():
    report = guard.find_gaps([T("public.open_table", rls=False, has_policy=False)])

    assert report.no_rls == ["public.open_table"]
    assert report.missing == []


@pytest.mark.parametrize(
    "state",
    [
        T("public.t", True, True, restrictive=False),  # permissive would OR, not AND
        T("public.t", True, True, for_authenticated=False),
        T("public.t", True, True, checks_client_id=False),
    ],
)
def test_a_policy_that_would_not_deny_fails(state):
    report = guard.find_gaps([state])

    assert report.wrong == ["public.t"]


def test_the_report_lists_names_in_order():
    report = guard.find_gaps([T("public.b", True, False), T("public.a", True, False)])

    assert report.missing == ["public.a", "public.b"]


def test_no_database_url_is_a_usage_error(monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert guard.main(["--env", "prod"]) == 2
    assert "no database URL" in capsys.readouterr().err
