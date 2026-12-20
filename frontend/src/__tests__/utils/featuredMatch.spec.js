import { describe, expect, it } from 'vitest';
import {
  featuredHasScore,
  featuredMetaLine,
  featuredResultLine,
  featuredState,
  featuredStatusLabel,
  featuredWinner,
} from '@/utils/featuredMatch';

const match = (over = {}) => ({
  home_team_name: 'IFA',
  away_team_name: 'Bayside FC',
  match_status: 'completed',
  home_score: 3,
  away_score: 1,
  ...over,
});
const NOW = Date.parse('2026-12-20T12:00:00Z');
const kicksOff = iso =>
  featuredStatusLabel(
    match({ match_status: 'scheduled', scheduled_kickoff: iso }),
    NOW
  );

describe('featured match', () => {
  it('reads the state from the status', () => {
    expect(featuredState('live')).toBe('live');
    expect(featuredState('in_progress')).toBe('live');
    expect(featuredState('forfeit')).toBe('final');
    expect(featuredState('scheduled')).toBe('upcoming');
    expect(featuredState(undefined)).toBe('upcoming');
  });

  it('never gives an unplayed or half-entered match a score', () => {
    expect(
      featuredHasScore(
        match({ match_status: 'scheduled', home_score: 0, away_score: 0 })
      )
    ).toBe(false);
    expect(featuredHasScore(match({ away_score: null }))).toBe(false);
    expect(featuredWinner(match({ away_score: null }))).toBeNull();
    expect(featuredResultLine(match({ away_score: null }))).toBeNull();
    expect(featuredHasScore(match({ home_score: 0, away_score: 0 }))).toBe(
      true
    );
  });

  it('says who won, higher score first, or that it was a draw', () => {
    expect(featuredResultLine(match())).toBe('IFA won 3–1');
    expect(featuredResultLine(match({ home_score: 0 }))).toBe(
      'Bayside FC won 1–0'
    );
    expect(featuredResultLine(match({ home_score: 1 }))).toBe('Drew 1–1');
  });

  it('counts down in days, then hours, and never after the match', () => {
    expect(kicksOff('2026-12-22T12:00:00Z')).toBe('Kicks off in 2 days');
    expect(kicksOff('2026-12-21T12:00:00Z')).toBe('Kicks off in 1 day');
    expect(kicksOff('2026-12-20T12:10:00Z')).toBe('Kicks off in 1 hour');
    expect(kicksOff('2026-12-20T11:00:00Z')).toBe('Kicking off');
    expect(kicksOff(null)).toBe('Time TBC');
    expect(kicksOff('nonsense')).toBe('Time TBC');
    expect(featuredStatusLabel(match(), NOW)).toBe('Full-time');
  });

  it('leaves missing parts out of the details line', () => {
    expect(
      featuredMetaLine({
        age_group_name: 'U15',
        division_name: 'Unknown',
        match_date: '2026-12-20',
      })
    ).toBe('U15 · 2026-12-20');
    expect(featuredMetaLine({})).toBe('');
  });
});
