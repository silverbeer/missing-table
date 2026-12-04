-- SB-2001: who is asking, so an admin can create the right invite.
-- Player: age group, level (HG/AD) and jersey number. Fan: age group and
-- level optional (one team -> team_fan, none -> club_fan).
-- Nullable: requests made before this keep nulls ("not asked"), not a guess.

ALTER TABLE public.invite_requests
    ADD COLUMN IF NOT EXISTS requester_role text,
    ADD COLUMN IF NOT EXISTS age_group_id integer REFERENCES public.age_groups(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS team_level text,
    ADD COLUMN IF NOT EXISTS jersey_number smallint;

ALTER TABLE public.invite_requests
    DROP CONSTRAINT IF EXISTS invite_requests_requester_role_check,
    ADD CONSTRAINT invite_requests_requester_role_check
        CHECK (requester_role IS NULL OR requester_role IN ('player', 'fan')),
    DROP CONSTRAINT IF EXISTS invite_requests_team_level_check,
    ADD CONSTRAINT invite_requests_team_level_check
        CHECK (team_level IS NULL OR team_level IN ('hg', 'ad')),
    DROP CONSTRAINT IF EXISTS invite_requests_jersey_number_check,
    ADD CONSTRAINT invite_requests_jersey_number_check
        CHECK (jersey_number IS NULL OR jersey_number BETWEEN 0 AND 99),
    DROP CONSTRAINT IF EXISTS invite_requests_player_profile_check,
    ADD CONSTRAINT invite_requests_player_profile_check
        CHECK (requester_role IS DISTINCT FROM 'player'
               OR (age_group_id IS NOT NULL AND team_level IS NOT NULL AND jersey_number IS NOT NULL));

COMMENT ON COLUMN public.invite_requests.requester_role IS 'player | fan (SB-2001); null on requests made before it was asked';
COMMENT ON COLUMN public.invite_requests.team_level IS 'hg | ad (SB-2001)';
