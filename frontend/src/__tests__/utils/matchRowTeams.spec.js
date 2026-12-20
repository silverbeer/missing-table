import { describe, it, expect } from 'vitest';
import {
  liveFirst,
  matchResult,
  matchRowStatus,
  matchTeams,
} from '@/utils/matchRow';

const match = (extra = {}) => ({
  match_date: '2026-10-10',
  match_status: 'completed',
  home_team_id: 1,
  away_team_id: 2,
  home_team_name: 'Home FC',
  away_team_name: 'Away FC',
  home_score: 2,
  away_score: 1,
  ...extra,
});

describe('matchTeams', () => {
  it('marks the winner and the loser', () => {
    const { away, home } = matchTeams(match());
    expect([home.icon, home.bold]).toEqual(['✓', true]);
    expect([away.icon, away.bold]).toEqual(['✗', false]);
  });

  it('marks a draw on both sides', () => {
    const { away, home } = matchTeams(match({ away_score: 2 }));
    expect([away.icon, home.icon]).toEqual(['=', '=']);
  });

  it('marks nobody before there is a result', () => {
    for (const extra of [{ match_status: 'live' }, { home_score: null }]) {
      const { away, home } = matchTeams(match(extra));
      expect([away.icon, home.icon]).toEqual(['', '']);
    }
  });

  it('names the opponent for one team, with where it is played', () => {
    expect(matchTeams(match(), 1)).toMatchObject({
      prefix: 'vs',
      opponent: { name: 'Away FC' },
    });
    expect(matchTeams(match(), 2)).toMatchObject({
      prefix: '@',
      opponent: { name: 'Home FC' },
    });
  });
});

describe('matchResult', () => {
  it('reads from the side of the team', () => {
    expect(matchResult(match(), 1)).toBe('W');
    expect(matchResult(match(), 2)).toBe('L');
    expect(matchResult(match({ away_score: 2 }), 1)).toBe('D');
    expect(matchResult(match(), 9)).toBe('');
  });

  it('is a dash while live, or with no score entered', () => {
    expect(matchResult(match({ match_status: 'live' }), 1)).toBe('-');
    expect(matchResult(match({ away_score: null }), 1)).toBe('-');
  });
});

describe('matchRowStatus', () => {
  it('pulses only for a live-scored match', () => {
    const live = { match_status: 'live' };
    expect(matchRowStatus({ ...live, scoring_mode: 'live' }).live).toBe(true);
    expect(matchRowStatus({ ...live, scoring_mode: 'manual' })).toEqual({
      label: 'In Progress',
      live: false,
      inProgress: true,
    });
  });

  it('names the rest', () => {
    expect(matchRowStatus(match()).label).toBe('FT');
    expect(matchRowStatus({ match_status: 'postponed' }).label).toBe(
      'Postponed'
    );
    expect(matchRowStatus({}).label).toBe('Scheduled');
  });
});

describe('liveFirst', () => {
  it('puts a live match first, then goes by date and kick-off', () => {
    const at = (id, date, time, status = 'scheduled') => ({
      id,
      match_date: date,
      scheduled_kickoff: time && `${date}T${time}:00Z`,
      match_status: status,
    });
    const sorted = [
      at('late', '2026-10-10', '18:00'),
      at('early', '2026-10-10', '13:00'),
      at('before', '2026-10-09', null),
      at('live', '2026-10-11', '13:00', 'live'),
    ].sort(liveFirst);
    expect(sorted.map(m => m.id)).toEqual(['live', 'before', 'early', 'late']);
  });
});
