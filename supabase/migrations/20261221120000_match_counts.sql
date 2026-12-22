-- SB-2286: count a season's matches in the database, not in Python.
--
-- The filter helpers (leagues present, divisions present, competitions present)
-- paged every match of a season through PostgREST, 1,000 rows at a time, only
-- to count them: 16 sequential reads for 2026-2027's 15,700 matches, 2-3.5 s
-- on a cache miss. This returns the same counts as a few hundred grouped rows.
--
-- "played" is the rule in dao/standings.py filter_completed_matches: a status
-- of completed or forfeit, or, with no status at all, a date not in the future.
-- Read through matches_with_test so the test partition is filtered exactly as
-- every other read path does (SB-591).

CREATE OR REPLACE FUNCTION public.match_counts(
    p_season_id integer DEFAULT NULL,
    p_age_group_id integer DEFAULT NULL,
    p_include_test boolean DEFAULT false
)
RETURNS TABLE (
    division_id integer,
    age_group_id integer,
    match_type_id integer,
    matches bigint,
    played bigint
)
LANGUAGE sql
STABLE
SET search_path = public
AS $$
    SELECT
        m.division_id,
        m.age_group_id,
        m.match_type_id,
        count(*) AS matches,
        count(*) FILTER (
            WHERE m.match_status IN ('completed', 'forfeit')
               OR (m.match_status IS NULL AND m.match_date <= current_date)
        ) AS played
    FROM public.matches_with_test m
    WHERE (p_include_test OR NOT m.is_test)
      AND (p_season_id IS NULL OR m.season_id = p_season_id)
      AND (p_age_group_id IS NULL OR m.age_group_id = p_age_group_id)
    GROUP BY m.division_id, m.age_group_id, m.match_type_id;
$$;

COMMENT ON FUNCTION public.match_counts(integer, integer, boolean) IS
    'Match counts per (division, age group, match type) for a season: all and played. '
    'Backs the leagues/divisions/competitions-present filters (SB-2286).';

REVOKE ALL ON FUNCTION public.match_counts(integer, integer, boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.match_counts(integer, integer, boolean) TO service_role;
