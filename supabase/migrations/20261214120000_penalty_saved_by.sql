-- SB-2134: who saved a penalty shootout kick.
--
-- A missed kick (penalty_scored = false) may be a save by the other side's
-- keeper. Recorded on the kick itself; never a goal, assist or player stat.
-- The name is denormalized for display, like assist_player_name.

ALTER TABLE public.match_events
  ADD COLUMN IF NOT EXISTS saved_by_player_id integer REFERENCES public.players(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS saved_by_player_name text;

COMMENT ON COLUMN public.match_events.saved_by_player_id IS
  'Keeper who saved a missed penalty shootout kick (penalty_kick, penalty_scored = false only)';
COMMENT ON COLUMN public.match_events.saved_by_player_name IS
  'Denormalized display name of the keeper who saved the kick';

-- A save only on a missed shootout kick.
ALTER TABLE public.match_events
  DROP CONSTRAINT IF EXISTS match_events_saved_by_check;
ALTER TABLE public.match_events
  ADD CONSTRAINT match_events_saved_by_check
  CHECK (
    (saved_by_player_id IS NULL AND saved_by_player_name IS NULL)
    OR (event_type::text = 'penalty_kick' AND penalty_scored = false)
  );
