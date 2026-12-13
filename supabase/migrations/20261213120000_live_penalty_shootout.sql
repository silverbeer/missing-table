-- SB-2127: score a penalty shootout live, kick by kick.
--
-- A level match in a competition that settles draws on penalties (Flex, MLS
-- NEXT Fest, a tournament knockout) used to jump from the second half straight
-- to full time: the scorer had nowhere to record the shootout.
--
-- 1. matches.shootout_start: when the shootout began. NULL = no shootout was
--    started live (the match may still carry a scraped shootout in
--    home/away_penalty_score; those columns stay the one place the result
--    lives).
ALTER TABLE public.matches
    ADD COLUMN IF NOT EXISTS shootout_start TIMESTAMPTZ;

-- How many kicks each side takes before sudden death: best of 3 at U15, best
-- of 5 at U16 at MLS NEXT Fest. Chosen by the scorer when going to pens.
ALTER TABLE public.matches
    ADD COLUMN IF NOT EXISTS shootout_best_of SMALLINT
    CHECK (shootout_best_of IS NULL OR shootout_best_of BETWEEN 1 AND 10);

COMMENT ON COLUMN public.matches.shootout_best_of IS
    'SB-2127: kicks per side before sudden death in a live shootout (e.g. 3 or 5). NULL = no live shootout.';

COMMENT ON COLUMN public.matches.shootout_start IS
    'SB-2127: when a live-scored penalty shootout began. NULL = none started live. '
    'The result itself is home/away_penalty_score.';

-- 2. A penalty_kick event per kick (keeps every existing type).
ALTER TABLE public.match_events
  DROP CONSTRAINT IF EXISTS match_events_event_type_check;

ALTER TABLE public.match_events
  ADD CONSTRAINT match_events_event_type_check
  CHECK (event_type::text = ANY (ARRAY[
    'goal', 'message', 'status_change', 'substitution', 'red_card', 'yellow_card', 'position_change',
    'penalty_kick'
  ]::text[]));

-- 3. Whether the kick went in. NULL on every other event type.
ALTER TABLE public.match_events
  ADD COLUMN IF NOT EXISTS penalty_scored BOOLEAN;

COMMENT ON COLUMN public.match_events.penalty_scored IS
  'SB-2127: penalty_kick events only, true = scored, false = missed/saved; NULL otherwise. '
  'A shootout kick is never a goal: it does not touch the score or player stats.';

ALTER TABLE public.match_events
  DROP CONSTRAINT IF EXISTS match_events_penalty_scored_check;

ALTER TABLE public.match_events
  ADD CONSTRAINT match_events_penalty_scored_check
  CHECK ((event_type::text = 'penalty_kick') = (penalty_scored IS NOT NULL));

-- matches_with_test froze its column list at creation (SELECT m.* is expanded
-- once), so the new column is invisible to the read path until the view is
-- rebuilt. Same definition as 20261129120000_match_location.sql.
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
