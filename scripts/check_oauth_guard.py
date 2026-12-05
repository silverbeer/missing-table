#!/usr/bin/env python3
"""
OAuth-client guard (SB-1970).

Supabase's OAuth 2.1 server gives a connector (Claude Desktop, claude.ai) a
normal session token plus a `client_id` claim. Such a token must reach MT only
through mt-mcp, which caps it; on PostgREST, Realtime and Storage it would
carry the person's full RLS rights. Migration 20261205120000_deny_oauth_clients
puts a RESTRICTIVE `oauth_clients_denied` policy on every RLS table. This check
fails when a table lacks it, so a new table cannot quietly reopen the hole.

Two halves, as check_migration_drift.py:
  - find_gaps() / render_report()  → pure, no IO
  - fetch_tables()                 → the only DB touch

Usage:
    DATABASE_URL=postgresql://... python scripts/check_oauth_guard.py --env prod

Exits 0 when every table is guarded, 1 otherwise.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field

POLICY = "oauth_clients_denied"

# Every public table plus Storage's objects. Views are not listed: all of MT's
# are security_invoker, so their base tables' policies apply.
_QUERY = """
SELECT n.nspname, c.relname, c.relrowsecurity,
       p.policyname IS NOT NULL,
       coalesce(p.permissive = 'RESTRICTIVE', false),
       coalesce('authenticated' = ANY(p.roles), false),
       coalesce(p.qual ILIKE '%%client_id%%' AND p.with_check ILIKE '%%client_id%%', false)
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_policies p
  ON p.schemaname = n.nspname AND p.tablename = c.relname AND p.policyname = %s
WHERE c.relkind IN ('r', 'p')
  AND (n.nspname = 'public' OR (n.nspname = 'storage' AND c.relname = 'objects'))
"""


@dataclass(frozen=True)
class TableState:
    """One table's guard, as the database reports it."""

    name: str
    rls: bool
    has_policy: bool
    restrictive: bool = True
    for_authenticated: bool = True
    checks_client_id: bool = True


@dataclass
class GuardReport:
    no_rls: list[str] = field(
        default_factory=list
    )  # RLS off: every role reads everything granted
    missing: list[str] = field(default_factory=list)  # no oauth_clients_denied policy
    wrong: list[str] = field(default_factory=list)  # policy exists but would not deny

    @property
    def ok(self) -> bool:
        return not (self.no_rls or self.missing or self.wrong)


def find_gaps(tables: list[TableState]) -> GuardReport:
    """Pure: which tables an OAuth client token could still reach."""
    report = GuardReport()
    for t in sorted(tables, key=lambda t: t.name):
        if not t.rls:
            report.no_rls.append(t.name)
        elif not t.has_policy:
            report.missing.append(t.name)
        elif not (t.restrictive and t.for_authenticated and t.checks_client_id):
            report.wrong.append(t.name)
    return report


def fetch_tables(db_url: str) -> list[TableState]:
    import psycopg2  # imported lazily so the pure logic stays import-light

    conn = psycopg2.connect(db_url)
    try:
        conn.set_session(readonly=True)
        with conn.cursor() as cur:
            cur.execute(_QUERY, (POLICY,))
            return [
                TableState(
                    name=f"{schema}.{name}",
                    rls=rls,
                    has_policy=has_policy,
                    restrictive=restrictive,
                    for_authenticated=for_auth,
                    checks_client_id=checks,
                )
                for schema, name, rls, has_policy, restrictive, for_auth, checks in cur.fetchall()
            ]
    finally:
        conn.close()


def render_report(env: str, report: GuardReport, total: int) -> str:
    lines = [f"OAuth-client guard — env: {env}"]
    if report.ok:
        lines.append(f"✓ all {total} tables deny OAuth client tokens ({POLICY})")
        return "\n".join(lines)
    lines.append("✗ OAuth client tokens can reach these tables")
    sections = (
        ("RLS disabled (enable RLS, then add the policy):", report.no_rls),
        (
            f"No {POLICY} policy (see 20261205120000_deny_oauth_clients.sql):",
            report.missing,
        ),
        (
            f"{POLICY} is not RESTRICTIVE, for authenticated, on client_id:",
            report.wrong,
        ),
    )
    for title, names in sections:
        if names:
            lines += ["", f"  {title}", *(f"    - {n}" for n in names)]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OAuth-client guard (SB-1970)")
    parser.add_argument("--env", default=os.getenv("APP_ENV", "local"))
    parser.add_argument("--db-url", default=os.getenv("DATABASE_URL"))
    args = parser.parse_args(argv)
    if not args.db_url:
        print(
            "error: no database URL (set DATABASE_URL or pass --db-url)",
            file=sys.stderr,
        )
        return 2
    tables = fetch_tables(args.db_url)
    report = find_gaps(tables)
    print(render_report(args.env, report, len(tables)))
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
