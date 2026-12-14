-- Which tournaments count in the MT Power Rating (SB-2141)
--
-- Until now every tournament loaded into MT was rated. Some are pre-season
-- showcases played as friendlies (Copa Rayados East Coast, Aug 2026), which
-- should not move a rating. So rating a tournament is opt-in: false by
-- default, set for the events that are competitive (MLS NEXT Fest now; the
-- Generation adidas Cup, the spring MLS NEXT Flex event and MLS NEXT Cup when
-- they are loaded).

ALTER TABLE public.tournaments
    ADD COLUMN IF NOT EXISTS counts_for_power_rating boolean NOT NULL DEFAULT false;

COMMENT ON COLUMN public.tournaments.counts_for_power_rating IS
    'True when this tournament''s matches count in the MT Power Rating. Opt-in: pre-season showcases stay false (SB-2141).';

-- 2026 MLS NEXT Fest. Matched on id and name together, so a database where
-- id 9 is some other tournament (or does not exist) is left alone.
UPDATE public.tournaments
   SET counts_for_power_rating = true
 WHERE id = 9 AND name = '2026 MLS NEXT Fest';
