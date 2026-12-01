-- SB-1927: Tournament Match of the Day per stage within each age group.
-- SB-1925: provenance for picks written by the motd-agent's service account.
--
-- SB-1750 made the slot (tournament, day, age group). An MLS NEXT Fest day
-- plays several competitions inside one age group: on 2026-12-08 U16 has the
-- Showcase, the AD Cup round of 16 and the GA Cup Qualifier. Each gets its own
-- pick, so the slot becomes (tournament, day, age group, stage).
--
-- `stage` is the match's stage key: the competition its tournament_group
-- names, else its round (match_stage_of in backend/dao/tournament_filters.py,
-- the rule behind the Stage chips). It is written by the backend from the
-- match, never by the caller. '' means the match has no round: a tournament
-- without stages keeps one slot a day per age group. It is NOT NULL so the
-- UNIQUE key treats "no stage" as one slot rather than letting NULLs repeat.
--
-- Existing rows get '' (production held none when this was written). A row
-- read back with '' reports its match's stage; the next pick for that slot
-- writes the real key.
--
-- Apply right before deploying the SB-1927 backend: the old backend upserts
-- on the SB-1750 triple, which no longer has a constraint to match.

ALTER TABLE public.tournament_match_of_the_day
    ADD COLUMN IF NOT EXISTS stage text NOT NULL DEFAULT '';

ALTER TABLE public.tournament_match_of_the_day
    ADD COLUMN IF NOT EXISTS selected_by_service text;

ALTER TABLE public.tournament_match_of_the_day
    DROP CONSTRAINT IF EXISTS motd_one_per_slot;
ALTER TABLE public.tournament_match_of_the_day
    DROP CONSTRAINT IF EXISTS motd_one_per_stage_slot;
ALTER TABLE public.tournament_match_of_the_day
    ADD CONSTRAINT motd_one_per_stage_slot UNIQUE (tournament_id, match_date, age_group_id, stage);

COMMENT ON TABLE public.tournament_match_of_the_day IS
    'SB-1559, SB-1750, SB-1927: one featured match per tournament, day, age group and stage.';

COMMENT ON COLUMN public.tournament_match_of_the_day.stage IS
    'Stage key of the picked match (match_stage_of): a competition such as ad_cup, else its round; '''' for no round. Part of the slot key.';

COMMENT ON COLUMN public.tournament_match_of_the_day.selected_by_service IS
    'SB-1925: the service account that wrote the pick (e.g. motd-agent); selected_by is null then.';
