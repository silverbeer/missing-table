/**
 * Fest Story card helpers (SB-1883).
 *
 * The default fixture is a side with no dossier data: most teams have none,
 * and absent must stay absent (null / []), never a 0 that claims a
 * measurement nobody made.
 */

import { describe, it, expect } from 'vitest';
import {
  festKickoff,
  fieldLabel,
  groupLabel,
  headline,
  isFestTournament,
  matchupLabel,
  ordinal,
  sideStats,
} from '@/utils/festCard';

const form = results =>
  results.map((result, i) => ({
    match_id: i,
    result,
    score: '1-0',
    opponent: { name: `Opp ${i}` },
  }));

const leagueConf = overrides => ({
  kind: 'league',
  division: { id: 1, name: 'Northeast', league: 'Homegrown' },
  league: 'Homegrown',
  position: 9,
  table_size: 20,
  wins: 3,
  draws: 1,
  losses: 3,
  gf: 13,
  no_results: false,
  ...overrides,
});

const side = ({ conferences = [], results = [], badges = [], error } = {}) => ({
  dossier: { conferences, form: form(results), error: error ?? null },
  badges,
});

describe('isFestTournament', () => {
  it('matches MLS NEXT Fest regardless of case', () => {
    expect(isFestTournament({ tournament_name: '2026 MLS NEXT Fest' })).toBe(
      true
    );
    expect(isFestTournament({ tournament_name: 'mls next fest' })).toBe(true);
  });

  it('rejects other tournaments and plain matches', () => {
    expect(isFestTournament({ tournament_name: 'MLS NEXT Cup' })).toBe(false);
    expect(isFestTournament({ tournament_name: null })).toBe(false);
    expect(isFestTournament(null)).toBe(false);
  });
});

describe('ordinal', () => {
  it.each([
    [1, '1st'],
    [2, '2nd'],
    [3, '3rd'],
    [9, '9th'],
    [11, '11th'],
    [12, '12th'],
    [13, '13th'],
    [21, '21st'],
  ])('%i → %s', (n, expected) => {
    expect(ordinal(n)).toBe(expected);
  });
});

describe('sideStats', () => {
  it('reads the league conference, not Flex', () => {
    const s = sideStats(
      side({
        conferences: [
          {
            ...leagueConf({}),
            kind: 'flex',
            division: { name: 'New England' },
            league: 'Flex',
            position: 2,
          },
          leagueConf({}),
        ],
      })
    );
    expect(s).toMatchObject({
      conference: 'Northeast',
      league: 'Homegrown',
      position: 9,
      tableSize: 20,
      record: '3-1-3',
      goals: 13,
    });
  });

  it('reverses form so the newest result is last (on the right)', () => {
    // API order is newest first: D was the most recent match.
    const s = sideStats(side({ results: ['D', 'W', 'W', 'W', 'W'] }));
    expect(s.last5).toEqual(['W', 'W', 'W', 'W', 'D']);
  });

  it('keeps only the five most recent results', () => {
    const s = sideStats(side({ results: ['L', 'W', 'W', 'W', 'W', 'D', 'D'] }));
    expect(s.last5).toEqual(['W', 'W', 'W', 'W', 'L']);
  });

  it('returns null, never 0, for a team with no data', () => {
    const s = sideStats(side());
    expect(s).toEqual({
      conference: null,
      league: null,
      position: null,
      tableSize: null,
      record: null,
      goals: null,
      last5: [],
    });
  });

  it('keeps the conference but no numbers when it has no results', () => {
    const s = sideStats(
      side({ conferences: [leagueConf({ no_results: true })] })
    );
    expect(s.conference).toBe('Northeast');
    expect(s.position).toBeNull();
    expect(s.record).toBeNull();
    expect(s.goals).toBeNull();
  });

  it('treats a dossier error or a missing side as absent', () => {
    const errored = side({
      conferences: [leagueConf({})],
      results: ['W'],
      error: 'boom',
    });
    expect(sideStats(errored).position).toBeNull();
    expect(sideStats(errored).last5).toEqual([]);
    expect(sideStats(null).record).toBeNull();
  });
});

describe('headline', () => {
  const names = { home: 'IFA', away: 'AC River' };

  it('leads with an unbeaten run of 4+ from the newest result', () => {
    const h = headline(
      side({ results: ['D', 'W', 'W', 'W', 'W'] }),
      side(),
      names
    );
    expect(h).toEqual({
      eyebrow: 'IFA · On form',
      text: 'Unbeaten in last 5 — 4 wins, 1 draw',
    });
  });

  it('leaves out a zero part of the run', () => {
    const h = headline(
      side({ results: ['W', 'W', 'W', 'W', 'W'] }),
      side(),
      names
    );
    expect(h.text).toBe('Unbeaten in last 5 — 5 wins');
  });

  it('counts the run from the newest result and stops at a loss', () => {
    // Newest first: W W W L … → run of 3, not enough.
    const h = headline(
      side({ results: ['W', 'W', 'W', 'L', 'W'] }),
      side(),
      names
    );
    expect(h).toBeNull();
  });

  it('prefers form over a badge, and away form over a home badge', () => {
    const badge = {
      board: 'pro_wins',
      title: 'Wins over pro academies',
      rank: 5,
    };
    const h = headline(
      side({ badges: [badge] }),
      side({ results: ['W', 'D', 'W', 'W'] }),
      names
    );
    expect(h.eyebrow).toBe('AC River · On form');
    expect(h.text).toBe('Unbeaten in last 4 — 3 wins, 1 draw');
  });

  it('uses a top-10 national badge next', () => {
    const h = headline(
      side({
        badges: [
          { title: 'Goals scored', rank: 14 },
          { title: 'Wins over pro academies', rank: 5 },
        ],
      }),
      side({ conferences: [leagueConf({ position: 1 })] }),
      names
    );
    expect(h).toEqual({
      eyebrow: 'IFA · #5 nationally',
      text: 'Wins over pro academies',
    });
  });

  it('falls back to a top-three table place', () => {
    const top = headline(
      side(),
      side({
        conferences: [
          leagueConf({ position: 1, division: { name: 'Frontier' } }),
        ],
      }),
      names
    );
    expect(top).toEqual({
      eyebrow: 'AC River · 1st in Frontier',
      text: 'Top of the Frontier table',
    });

    const third = headline(
      side({ conferences: [leagueConf({ position: 3 })] }),
      side(),
      names
    );
    expect(third).toEqual({
      eyebrow: 'IFA · 3rd in Northeast',
      text: '3rd of 20 in Northeast',
    });
  });

  it('home wins a tie at the same level', () => {
    const h = headline(
      side({ conferences: [leagueConf({ position: 2 })] }),
      side({ conferences: [leagueConf({ position: 1 })] }),
      names
    );
    expect(h.eyebrow).toBe('IFA · 2nd in Northeast');
  });

  it('is null when nothing qualifies', () => {
    expect(
      headline(
        side({
          conferences: [leagueConf({ position: 9 })],
          results: ['W', 'L'],
          badges: [{ title: 'x', rank: 40 }],
        }),
        side(),
        names
      )
    ).toBeNull();
    expect(headline(null, null, names)).toBeNull();
  });
});

describe('matchupLabel', () => {
  it('names a shared MLS NEXT league', () => {
    expect(matchupLabel({ league: 'Homegrown' }, { league: 'Homegrown' })).toBe(
      'MLS NEXT Homegrown Matchup'
    );
    expect(matchupLabel({ league: 'Academy' }, { league: 'Academy' })).toBe(
      'MLS NEXT Academy Matchup'
    );
  });

  it('says Fest otherwise, including when a league is unknown', () => {
    expect(matchupLabel({ league: 'Homegrown' }, { league: 'Academy' })).toBe(
      'MLS NEXT Fest Matchup'
    );
    expect(matchupLabel({ league: null }, { league: null })).toBe(
      'MLS NEXT Fest Matchup'
    );
  });
});

describe('fieldLabel', () => {
  it('swaps the hyphen separator for a middle dot', () => {
    expect(fieldLabel('Arizona Athletic Grounds - Field 20')).toBe(
      'Arizona Athletic Grounds · Field 20'
    );
  });

  it('is null when blank', () => {
    expect(fieldLabel('  ')).toBeNull();
    expect(fieldLabel(null)).toBeNull();
  });
});

describe('groupLabel', () => {
  it('abbreviates the group number', () => {
    expect(groupLabel('Showcase · Group 17')).toBe('Showcase G17');
  });

  it('returns anything else trimmed, and null when blank', () => {
    expect(groupLabel('  Bracket A ')).toBe('Bracket A');
    expect(groupLabel('')).toBeNull();
    expect(groupLabel(null)).toBeNull();
  });
});

describe('festKickoff', () => {
  it('shows kickoff in the venue time zone, with no space before PM', () => {
    // 03:00Z on the 11th is 8pm on the 10th in Arizona (no DST).
    expect(
      festKickoff({
        scheduled_kickoff: '2026-12-11T03:00:00Z',
        tournament_location: 'Mesa, Arizona',
      })
    ).toEqual({ day: 'THU', date: 'DEC 10', time: '8:00PM' });
  });

  it('falls back to match_date with no time when there is no kickoff', () => {
    expect(festKickoff({ match_date: '2026-12-10' })).toEqual({
      day: 'THU',
      date: 'DEC 10',
      time: null,
    });
  });

  it('is empty when nothing is known', () => {
    expect(festKickoff({})).toEqual({ day: null, date: null, time: null });
  });
});
