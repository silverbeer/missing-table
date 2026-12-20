import { describe, expect, it } from 'vitest';
import { scorePatch, withScore } from '@/composables/useInlineScoring';

const entered = { home_score: 2, away_score: 1 };

describe('scorePatch', () => {
  it('completes a scheduled match, and leaves any other status alone', () => {
    expect(scorePatch({ match_status: 'scheduled' }, entered)).toEqual({
      ...entered,
      match_status: 'completed',
    });
    expect(scorePatch({ match_status: 'live' }, entered)).toEqual(entered);
  });

  it('sends penalties only when they were entered', () => {
    expect(
      scorePatch(
        { match_status: 'completed' },
        { ...entered, home_penalty_score: 4, away_penalty_score: 3 }
      )
    ).toEqual({ ...entered, home_penalty_score: 4, away_penalty_score: 3 });
  });
});

describe('withScore', () => {
  it('keeps the team objects the answer does not carry', () => {
    const row = { id: 1, home_team: { name: 'IFA' }, home_score: null };
    const next = withScore(row, { id: 1, ...entered, status: 'completed' });
    expect(next.home_team).toEqual({ name: 'IFA' });
    expect(next.home_score).toBe(2);
    expect(next.match_status).toBe('completed');
  });
});
