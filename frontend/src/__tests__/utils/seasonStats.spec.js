import { describe, it, expect } from 'vitest';
import { seasonStats } from '@/utils/seasonStats';

const NOW = new Date('2026-12-20T12:00:00');
const match = (date, us, them, extra = {}) => ({
  match_date: date,
  match_status: 'completed',
  home_team_id: 1,
  away_team_id: 2,
  home_score: us,
  away_score: them,
  ...extra,
});

describe('seasonStats', () => {
  it('adds up the record, home and away', () => {
    const stats = seasonStats(
      [
        match('2026-09-05', 3, 1),
        match('2026-09-12', 1, 1),
        match('2026-09-19', 4, 0, { home_team_id: 2, away_team_id: 1 }),
      ],
      1,
      NOW
    );
    expect(stats).toMatchObject({
      matchesPlayed: 3,
      wins: 1,
      draws: 1,
      losses: 1,
      goalsFor: 4,
      goalsAgainst: 6,
      goalDifference: -2,
      points: 4,
    });
  });

  it('splits Fall from Spring', () => {
    const stats = seasonStats(
      [match('2026-03-07', 0, 2), match('2026-10-03', 2, 0)],
      1,
      NOW
    );
    expect(stats).toMatchObject({
      hasFallGames: true,
      fallWins: 1,
      fallLosses: 0,
      hasSpringGames: true,
      springWins: 0,
      springLosses: 1,
    });
  });

  it('keeps the last five, oldest first, whatever order they arrive in', () => {
    const won = ['2026-09-26', '2026-09-05', '2026-10-03', '2026-09-12'];
    const stats = seasonStats(
      [
        match('2026-10-10', 0, 1),
        ...won.map(date => match(date, 1, 0)),
        match('2026-09-19', 2, 2),
      ],
      1,
      NOW
    );
    expect(stats.lastFive).toEqual(['W', 'D', 'W', 'W', 'L']);
  });

  it('leaves out what has not been played, and other teams', () => {
    const stats = seasonStats(
      [
        match('2026-10-10', 1, 0, { match_status: 'live' }),
        match('2027-01-10', 1, 0),
        match('2026-10-10', 1, 0, { home_team_id: 8, away_team_id: 9 }),
      ],
      1,
      NOW
    );
    expect(stats.matchesPlayed).toBe(0);
    expect(stats.lastFive).toEqual([]);
  });

  it('copes with nothing at all', () => {
    expect(seasonStats(null, 1, NOW).matchesPlayed).toBe(0);
  });
});
