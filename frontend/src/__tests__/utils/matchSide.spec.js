import { describe, expect, it } from 'vitest';
import {
  headToHeadTotals,
  longDate,
  matchOutcome,
  opponentName,
  shortDate,
  teamScoreline,
  venueFor,
} from '@/utils/matchSide';

const match = (over = {}) => ({
  home_team_id: 1,
  away_team_id: 2,
  home_team_name: 'IFA',
  away_team_name: 'NEFC',
  home_score: 1,
  away_score: 3,
  ...over,
});

describe('a past match from one side', () => {
  it('puts that team’s goals first, so a win never reads 1–3', () => {
    expect(matchOutcome(match(), 2)).toBe('W');
    expect(teamScoreline(match(), 2)).toBe('3–1');
    expect(matchOutcome(match(), 1)).toBe('L');
    expect(teamScoreline(match(), 1)).toBe('1–3');
    expect(matchOutcome(match({ home_score: 3 }), 1)).toBe('D');
  });

  it('a score nobody reported is neither a draw nor 0–0', () => {
    for (const gap of [null, undefined]) {
      const m = match({ home_score: gap, away_score: gap });
      expect(matchOutcome(m, 1)).toBe('?');
      expect(teamScoreline(m, 1)).toBeNull();
    }
  });

  it('names the opponent and where it was played', () => {
    expect(opponentName(match(), 1)).toBe('NEFC');
    expect(opponentName(match(), 2)).toBe('IFA');
    expect(venueFor(match(), 1)).toBe('H');
    expect(venueFor(match(), 2)).toBe('A');
  });
});

describe('head-to-head totals', () => {
  it('follows the team, not the venue, and skips unreported matches', () => {
    const totals = headToHeadTotals(
      [
        match({ home_score: 2, away_score: 0 }),
        match({
          home_team_id: 2,
          away_team_id: 1,
          home_score: 0,
          away_score: 1,
        }),
        match({ home_score: 1, away_score: 1 }),
        match(),
        match({ home_score: null, away_score: null }),
      ],
      1
    );
    expect(totals).toEqual({ homeWins: 2, awayWins: 1, draws: 1 });
  });
});

describe('dates', () => {
  it('keeps the stored day, and is blank without one', () => {
    expect(shortDate('2026-11-21')).toBe('Nov 21');
    expect(longDate('2026-11-21')).toBe('Nov 21, 2026');
    expect(shortDate(null)).toBe('');
  });
});
