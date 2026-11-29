-- SB-1874: where a match is played.
--
-- MLS NEXT Fest messages from match-scraper carry `location` -- the venue and
-- pitch, e.g. "Arizona Athletic Grounds - Field 20" -- and MT dropped it:
-- only tournaments.location existed. Free text as the feed sends it, trimmed
-- and capped at 200 characters by the ingest worker.
--
-- NULL means the feed never said. The worker only ever fills or changes it,
-- so a later message without a location does not wipe one already stored.
ALTER TABLE public.matches
    ADD COLUMN IF NOT EXISTS location TEXT;

COMMENT ON COLUMN public.matches.location IS
    'Venue/pitch as sent by the feed (e.g. "Arizona Athletic Grounds - Field 20"), '
    'SB-1874. NULL = never provided; a blank resend does not clear it.';

-- matches_with_test froze its column list at creation (SELECT m.* is expanded
-- once), so the new column is invisible to the read path until the view is
-- rebuilt. Same definition as 20261028120000_match_side_age_groups.sql.
DROP VIEW IF EXISTS public.matches_with_test;

CREATE VIEW public.matches_with_test
WITH (security_invoker = true)
AS
SELECT
    m.*,
    (
        COALESCE(l.is_test,  false)   -- division -> league
     OR COALESCE(tr.is_test, false)   -- tournament
     OR COALESCE(hc.is_test, false)   -- home team -> club
     OR COALESCE(ac.is_test, false)   -- away team -> club
     OR COALESCE(hl.is_test, false)   -- home team -> league
     OR COALESCE(al.is_test, false)   -- away team -> league
    ) AS is_test
FROM public.matches m
LEFT JOIN public.divisions   d  ON d.id  = m.division_id
LEFT JOIN public.leagues     l  ON l.id  = d.league_id
LEFT JOIN public.tournaments tr ON tr.id = m.tournament_id
LEFT JOIN public.teams       ht ON ht.id = m.home_team_id
LEFT JOIN public.clubs       hc ON hc.id = ht.club_id
LEFT JOIN public.leagues     hl ON hl.id = ht.league_id
LEFT JOIN public.teams       at ON at.id = m.away_team_id
LEFT JOIN public.clubs       ac ON ac.id = at.club_id
LEFT JOIN public.leagues     al ON al.id = at.league_id;

COMMENT ON VIEW public.matches_with_test IS
    'public.matches plus a derived is_test flag: true when the match''s league, '
    'tournament, either club or either team''s league is is_test (SB-591 '
    'Phase 2). Read path only; write to public.matches. Non-test, non-admin '
    'viewers must filter is_test = false.';

GRANT SELECT ON public.matches_with_test TO anon, authenticated, service_role;
