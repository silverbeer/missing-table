-- Tournaments that score a level match on penalties (SB-2122)
--
-- At MLS NEXT Fest a Homegrown Showcase match level after regulation goes
-- straight to a shootout, and the shootout is worth points: winner 2, loser 1
-- (a regulation win is still 3). That is the Flex rule (SB-1027,
-- match_types.shootout_points), but every Fest match is match type
-- "Tournament", which other tournaments share — the GA Cup's group shootouts
-- are a bonus, not a result (SB-1918). So the rule is a property of the
-- tournament, read alongside the match type's: a match earns shootout points
-- when either says so.
--
-- A level match with no shootout recorded stays a draw, 1 point each. Fest's
-- Pro Player Pathway draws, and the U17/U19 Showcase draws the source reports
-- without a shootout, are draws.

ALTER TABLE public.tournaments
    ADD COLUMN IF NOT EXISTS shootout_points boolean NOT NULL DEFAULT false;

COMMENT ON COLUMN public.tournaments.shootout_points IS
    'True when a match of this tournament level after regulation, with a shootout recorded, is scored winner 2, loser 1 (MLS NEXT Fest). False leaves it to the match type (SB-2122).';

-- 2026 MLS NEXT Fest. Matched on id and name together, so a database where
-- id 9 is some other tournament (or does not exist) is left alone.
UPDATE public.tournaments
   SET shootout_points = true
 WHERE id = 9 AND name = '2026 MLS NEXT Fest';
