-- SB-1970: OAuth connector tokens reach MT through mt-mcp only, never PostgREST.
--
-- Supabase's OAuth 2.1 server (for Claude Desktop / claude.ai connectors) issues
-- a normal session token plus a `client_id` claim. Without this, a connector
-- token would read and write PostgREST, Realtime and Storage with the person's
-- full RLS rights (an admin's: ALL on matches, teams, user_profiles, ...), past
-- mt-mcp's read/my/self cap.
--
-- One RESTRICTIVE policy per table, ANDed with every permissive one: rows are
-- visible and writable only when the token carries no client_id. Session tokens
-- (web, iOS, Android) have none, so nothing changes for them; anon and the
-- service role are not `authenticated`, so they are untouched too.
--
-- New tables: scripts/check_oauth_guard.py (daily, Migration Drift Guard)
-- fails when an RLS table lacks this policy. Add it in the table's migration:
--
--   CREATE POLICY oauth_clients_denied ON public.<table> AS RESTRICTIVE
--       FOR ALL TO authenticated
--       USING ((SELECT auth.jwt() ->> 'client_id') IS NULL)
--       WITH CHECK ((SELECT auth.jwt() ->> 'client_id') IS NULL);
--
-- (SELECT auth.jwt()) is evaluated once per statement, not per row.

DO $$
DECLARE
    t record;
BEGIN
    FOR t IN
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind IN ('r', 'p')
          AND c.relrowsecurity
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS oauth_clients_denied ON public.%I', t.relname);
        EXECUTE format(
            'CREATE POLICY oauth_clients_denied ON public.%I AS RESTRICTIVE FOR ALL TO authenticated '
            'USING ((SELECT auth.jwt() ->> %L) IS NULL) WITH CHECK ((SELECT auth.jwt() ->> %L) IS NULL)',
            t.relname, 'client_id', 'client_id'
        );
    END LOOP;
END
$$;

DROP POLICY IF EXISTS oauth_clients_denied ON storage.objects;
CREATE POLICY oauth_clients_denied ON storage.objects AS RESTRICTIVE
    FOR ALL TO authenticated
    USING ((SELECT auth.jwt() ->> 'client_id') IS NULL)
    WITH CHECK ((SELECT auth.jwt() ->> 'client_id') IS NULL);
