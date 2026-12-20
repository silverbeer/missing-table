import { describe, expect, it } from 'vitest';
import { formatMinute } from '@/utils/eventMinute';
import {
  countdownTo,
  hasResult,
  hasShootout,
  kickoffDay,
  longMatchDate,
  matchMeta,
} from '@/utils/matchHero';

const done = { match_status: 'completed', home_score: 0, away_score: 0 };

describe('hasResult', () => {
  it('a 0-0 counts; a missing score or a match to come does not', () => {
    expect(hasResult(done)).toBe(true);
    expect(hasResult({ ...done, away_score: null })).toBe(false);
    expect(hasResult({ ...done, match_status: 'scheduled' })).toBe(false);
    expect(hasResult(null)).toBe(false);
  });

  it('a shootout needs both penalty scores', () => {
    const pens = { ...done, home_penalty_score: 4, away_penalty_score: 3 };
    expect(hasShootout(pens)).toBe(true);
    expect(hasShootout({ ...pens, away_penalty_score: null })).toBe(false);
  });
});

describe('countdownTo', () => {
  const now = Date.parse('2026-11-20T12:00:00Z');
  const match = {
    match_status: 'scheduled',
    scheduled_kickoff: '2026-11-21T14:30:00Z',
  };

  it('splits what is left', () => {
    expect(countdownTo(match, now)).toEqual({ days: 1, hours: 2, minutes: 30 });
  });

  it('is nothing once it has kicked off, or with no time set', () => {
    expect(countdownTo(match, now + 2 * 86400000)).toBeNull();
    expect(countdownTo({ ...match, match_status: 'live' }, now)).toBeNull();
    expect(countdownTo({ ...match, scheduled_kickoff: null }, now)).toBeNull();
  });
});

describe('kickoffDay', () => {
  const today = new Date(2026, 10, 20, 23, 30);

  it('says today and tomorrow, then the day on its own', () => {
    expect(kickoffDay('2026-11-20', today)).toMatch(/^Today · Fri/);
    expect(kickoffDay('2026-11-21', today)).toMatch(/^Tomorrow · Sat/);
    expect(kickoffDay('2026-11-22', today)).toMatch(/^Sun/);
    expect(kickoffDay(null, today)).toBeNull();
    expect(kickoffDay('soon', today)).toBeNull();
  });
});

describe('matchMeta', () => {
  const keys = match => matchMeta(match).map(i => i.key);

  it('shows a league match’s competition', () => {
    expect(
      keys({
        ...done,
        scheduled_kickoff: '2026-11-21T14:30:00Z',
        location: 'Field 2',
        match_type_name: 'League',
        age_group_name: 'U15',
        division: { leagues: { name: 'Homegrown' } },
        division_name: 'Northeast',
      })
    ).toEqual(['kickoff', 'venue', 'type', 'age', 'league', 'division']);
  });

  it('shows a tournament match’s group and round instead', () => {
    expect(
      keys({
        match_type_name: 'Tournament',
        tournament_group: 'Group 17',
        tournament_round: 'final',
        division_name: 'Northeast',
      })
    ).toEqual(['group', 'round']);
  });

  it('leaves out what nobody recorded, and a friendly’s division', () => {
    expect(
      keys({
        match_type_name: 'Friendly',
        location: 'Unknown',
        division_name: 'Northeast',
      })
    ).toEqual(['type']);
  });
});

describe('small labels', () => {
  it('formats a minute with its added time', () => {
    expect(formatMinute({ match_minute: 34 })).toBe("34'");
    expect(formatMinute({ match_minute: 45, extra_time: 2 })).toBe("45+2'");
    expect(formatMinute({ match_minute: null })).toBe('');
  });

  it('keeps the stored day', () => {
    expect(longMatchDate('2026-11-21')).toBe('Sat, Nov 21, 2026');
    expect(longMatchDate(null)).toBe('');
  });
});
