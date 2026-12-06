-- SB-2037: Instagram handles and hashtags for clubs, teams, tournaments and
-- leagues, so MT's posts can carry the right hashtags (now) and @mention the
-- right accounts (later, behind INSTAGRAM_MENTIONS_ENABLED).
--
-- handle:   same rules as user_profiles.instagram_handle: up to 30 characters,
--           stored without the @, letters, digits, '.' and '_'. Leagues get
--           no handle, only hashtags.
-- hashtags: stored without the #, letters, digits and '_', no duplicates
--           compared case-insensitively.
--
-- A team's handle replaces its club's (falls back to it when null); a team's
-- hashtags add to its club's. That is resolved in backend/services/
-- instagram_tags.py, not here.
--
-- Additive and nullable: nothing reads these until the code that does ships.

CREATE OR REPLACE FUNCTION public.instagram_hashtags_valid(tags text[])
RETURNS boolean
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT tags IS NULL OR (
        cardinality(tags) <= 30
        AND NOT EXISTS (
            SELECT 1 FROM unnest(tags) AS t(tag)
            WHERE tag IS NULL OR tag !~ '^[A-Za-z0-9_]{1,100}$'
        )
        AND (SELECT count(DISTINCT lower(tag)) FROM unnest(tags) AS t(tag)) = cardinality(tags)
    )
$$;

COMMENT ON FUNCTION public.instagram_hashtags_valid(text[]) IS
    'SB-2037: hashtags without #, [A-Za-z0-9_], no case-insensitive duplicates, at most 30 (Instagram''s per-caption cap)';

-- ── handles: clubs, teams, tournaments ──────────────────────────────────────

ALTER TABLE public.clubs ADD COLUMN IF NOT EXISTS instagram_handle character varying(30);
ALTER TABLE public.teams ADD COLUMN IF NOT EXISTS instagram_handle character varying(30);
ALTER TABLE public.tournaments ADD COLUMN IF NOT EXISTS instagram_handle character varying(30);

ALTER TABLE public.clubs
    ADD CONSTRAINT clubs_instagram_handle_format
    CHECK (instagram_handle IS NULL OR instagram_handle ~ '^[A-Za-z0-9._]{1,30}$');
ALTER TABLE public.teams
    ADD CONSTRAINT teams_instagram_handle_format
    CHECK (instagram_handle IS NULL OR instagram_handle ~ '^[A-Za-z0-9._]{1,30}$');
ALTER TABLE public.tournaments
    ADD CONSTRAINT tournaments_instagram_handle_format
    CHECK (instagram_handle IS NULL OR instagram_handle ~ '^[A-Za-z0-9._]{1,30}$');

COMMENT ON COLUMN public.clubs.instagram_handle IS 'Instagram username (without @). Admin-set (SB-2037)';
COMMENT ON COLUMN public.teams.instagram_handle IS 'Instagram username (without @); null falls back to the club''s. Admin-set (SB-2037)';
COMMENT ON COLUMN public.tournaments.instagram_handle IS 'Instagram username (without @). Admin-set (SB-2037)';

-- ── hashtags: clubs, teams, tournaments, leagues ────────────────────────────

ALTER TABLE public.clubs ADD COLUMN IF NOT EXISTS instagram_hashtags text[];
ALTER TABLE public.teams ADD COLUMN IF NOT EXISTS instagram_hashtags text[];
ALTER TABLE public.tournaments ADD COLUMN IF NOT EXISTS instagram_hashtags text[];
ALTER TABLE public.leagues ADD COLUMN IF NOT EXISTS instagram_hashtags text[];

ALTER TABLE public.clubs
    ADD CONSTRAINT clubs_instagram_hashtags_format CHECK (public.instagram_hashtags_valid(instagram_hashtags));
ALTER TABLE public.teams
    ADD CONSTRAINT teams_instagram_hashtags_format CHECK (public.instagram_hashtags_valid(instagram_hashtags));
ALTER TABLE public.tournaments
    ADD CONSTRAINT tournaments_instagram_hashtags_format CHECK (public.instagram_hashtags_valid(instagram_hashtags));
ALTER TABLE public.leagues
    ADD CONSTRAINT leagues_instagram_hashtags_format CHECK (public.instagram_hashtags_valid(instagram_hashtags));

COMMENT ON COLUMN public.clubs.instagram_hashtags IS 'Hashtags (without #) for posts about this club. Admin-set (SB-2037)';
COMMENT ON COLUMN public.teams.instagram_hashtags IS 'Hashtags (without #), added to the club''s. Admin-set (SB-2037)';
COMMENT ON COLUMN public.tournaments.instagram_hashtags IS 'Hashtags (without #) for posts about this tournament. Admin-set (SB-2037)';
COMMENT ON COLUMN public.leagues.instagram_hashtags IS 'Hashtags (without #) for posts about this league. Admin-set (SB-2037)';

-- ── the two known hashtags ──────────────────────────────────────────────────
-- No-ops where the rows do not exist (a fresh local database).

UPDATE public.clubs
   SET instagram_hashtags = ARRAY['ifanewengland']
 WHERE name = 'IFA' AND instagram_hashtags IS NULL;

UPDATE public.tournaments
   SET instagram_hashtags = ARRAY['mlsnextfest']
 WHERE name ILIKE '%MLS NEXT Fest%' AND instagram_hashtags IS NULL;
