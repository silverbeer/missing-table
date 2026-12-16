/**
 * The Power Rating's per-match update (power-rating.md "The model"), for the
 * How it works screen (SB-1811). The backend recompute job is the rating of
 * record; this copy exists so the worked example on screen is computed from
 * the formula it states rather than typed in, and a test holds both to it.
 */

export const START = 1500;
export const HOME_EDGE = 50;
export const K = 30;
export const K_PROVISIONAL = 60;
export const PROVISIONAL_MATCHES = 8;
// Pro academy squads' start above START, by age group (SB-2144). Mirrors
// PRO_START_OFFSET in backend mt_tools/power_rating.py.
export const PRO_START = { U16: 50, U17: 125, U19: 200 };
// Next season's start keeps this share of a team's distance from START
// (SB-2188). Mirrors ROLLOVER_CARRY in backend mt_tools/power_rating.py.
export const ROLLOVER_CARRY = 0.3;

/** Next season's starting rating from this season's final one. */
export const carriedOver = rating => START + ROLLOVER_CARRY * (rating - START);

/** Share of the points a team is expected to take; a draw counts half. */
export const expectedScore = (rTeam, rOpp, home = 0) =>
  1 / (1 + 10 ** (-(rTeam - rOpp + home) / 400));

/** G: 1 for a draw or 1-goal margin, 1.5 for 2 goals, 1.75 for 3 or more. */
export const marginFactor = goalDiff => {
  const margin = Math.abs(goalDiff);
  if (margin >= 3) return 1.75;
  if (margin === 2) return 1.5;
  return 1;
};

/** K × G × (S − E) for one side of a match, unrounded. */
export const ratingChange = ({
  rating,
  opponent,
  home = 0,
  goalsFor,
  goalsAgainst,
  k = K,
}) => {
  const diff = goalsFor - goalsAgainst;
  const s = diff > 0 ? 1 : diff < 0 ? 0 : 0.5;
  const e = expectedScore(rating, opponent, home);
  return k * marginFactor(diff) * (s - e);
};
