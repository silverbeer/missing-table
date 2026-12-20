import { expect, it } from 'vitest';
import { teamRecord } from '@/utils/matchSide';

const match = (home, hs, as, status = 'completed') => ({
  home_team_id: home,
  away_team_id: home === 1 ? 2 : 1,
  home_score: hs,
  away_score: as,
  match_status: status,
});

it("counts one team's finished matches, from its own side", () => {
  expect(
    teamRecord(
      [
        match(1, 3, 1),
        match(2, 0, 2),
        match(1, 1, 1),
        match(2, 4, 0, 'forfeit'),
        match(1, null, null, 'scheduled'),
        match(1, 5, 0, 'live'),
      ],
      1
    )
  ).toEqual({ played: 4, wins: 2, draws: 1, losses: 1, goalsFor: 6 });
});
