/**
 * bracketLayout (SB-2088): one placement for the bracket view and its share
 * card, and the card model built from it.
 */
import { describe, it, expect } from 'vitest';
import {
  bracketCard,
  bracketScore,
  isBracketWinner,
  placeBracket,
  splitBracketGroup,
} from '@/utils/bracketLayout';

const team = (id, name, logo = null) => ({
  id,
  name,
  club: logo ? { logo_url: logo } : null,
});
const m = (id, round, home, away, over = {}) => ({
  id,
  tournament_round: round,
  home_team: home,
  away_team: away,
  home_score: null,
  away_score: null,
  match_status: 'scheduled',
  match_date: '2026-12-08',
  ...over,
});
const done = (h, a, over = {}) => ({
  home_score: h,
  away_score: a,
  match_status: 'completed',
  ...over,
});

const T = Array.from({ length: 16 }, (_, i) => team(i + 1, `Team ${i + 1}`));
// A 16-team bracket: R16 slot k is teams 2k+1 v 2k+2.
const R16 = Array.from({ length: 8 }, (_, k) =>
  m(100 + k, 'round_of_16', T[2 * k], T[2 * k + 1])
);

describe('placeBracket', () => {
  it('honours tournament_round_order', () => {
    const cells = placeBracket([
      m(2, 'semifinal', T[0], T[1], { tournament_round_order: 1 }),
      m(1, 'semifinal', T[2], T[3], { tournament_round_order: 0 }),
    ]);
    expect(cells.semifinal.map(x => x.id)).toEqual([1, 2]);
  });

  it('puts a later match under its two feeders', () => {
    // Teams from R16 slots 6 and 7 meet in QF slot 3, whatever its id.
    const qf = m(1, 'quarterfinal', T[13], T[15]);
    const cells = placeBracket([...R16, qf]);
    expect(cells.quarterfinal[3]).toBe(qf);
    expect(cells.quarterfinal.slice(0, 3)).toEqual([null, null, null]);
  });

  it('falls back to id order', () => {
    const cells = placeBracket([
      m(9, 'semifinal', T[0], T[1]),
      m(3, 'semifinal', T[2], T[3]),
    ]);
    expect(cells.semifinal.map(x => x.id)).toEqual([3, 9]);
  });

  it('ignores rounds outside the tree', () => {
    const cells = placeBracket([m(1, 'third_place', T[0], T[1])]);
    expect(Object.values(cells).flat().filter(Boolean)).toEqual([]);
  });
});

describe('scores and winners', () => {
  it('a shootout decides a level match', () => {
    const x = m(1, 'final', T[0], T[1], {
      ...done(1, 1),
      home_penalty_score: 3,
      away_penalty_score: 4,
    });
    expect(isBracketWinner(x, 'away')).toBe(true);
    expect(isBracketWinner(x, 'home')).toBe(false);
    expect(bracketScore(x, 'away')).toBe('1 (4)');
  });

  it('an unplayed stored 0-0 is TBD, not a draw', () => {
    const x = m(1, 'final', T[0], T[1], { home_score: 0, away_score: 0 });
    expect(bracketScore(x, 'home')).toBe('TBD');
  });
});

describe('splitBracketGroup', () => {
  it.each([
    ['GA Cup Qualifier Bracket C', 'GA Cup Qualifier', 'Bracket C'],
    ['AD · Cup Bracket A', 'AD · Cup', 'Bracket A'],
    ['Bracket B', null, 'Bracket B'],
    ['Showcase', null, 'Showcase'],
  ])('%s', (group, eyebrow, title) => {
    expect(splitBracketGroup(group)).toEqual({ eyebrow, title });
  });
});

describe('bracketCard', () => {
  const meta = {
    tournamentName: '2026 MLS NEXT Fest',
    ageGroup: 'U16',
    group: 'GA Cup Qualifier Bracket C',
  };

  it('is null for a bracket with no matches', () => {
    expect(bracketCard([], meta)).toBeNull();
  });

  it('runs from the first round with a match to the final, TBD where not drawn', () => {
    const card = bracketCard(R16, meta);
    expect(card.rounds.map(r => r.key)).toEqual([
      'round_of_16',
      'quarterfinal',
      'semifinal',
      'final',
    ]);
    expect(card.rounds[1].cells).toEqual([null, null, null, null]);
    expect(card.eyebrow).toBe('GA Cup Qualifier');
    expect(card.title).toBe('Bracket C');
    expect(card.phase).toBe('preview');
  });

  it('holds at most four rounds: a 32-team bracket starts at the Round of 16', () => {
    const r32 = Array.from({ length: 16 }, (_, k) =>
      m(200 + k, 'round_of_32', team(100 + 2 * k), team(101 + 2 * k))
    );
    const card = bracketCard([...r32, ...R16], meta);
    expect(card.rounds[0].key).toBe('round_of_16');
    expect(card.rounds).toHaveLength(4);
  });

  it('a small bracket starts where it starts', () => {
    const card = bracketCard([m(1, 'semifinal', T[0], T[1])], meta);
    expect(card.rounds.map(r => r.key)).toEqual(['semifinal', 'final']);
  });

  it('carries a round date in the header only when its matches share one', () => {
    const mixed = [
      m(1, 'semifinal', T[0], T[1]),
      m(2, 'semifinal', T[2], T[3], { match_date: '2026-12-09' }),
    ];
    expect(bracketCard(R16, meta).rounds[0].date).toBe('Dec 8');
    expect(bracketCard(mixed, meta).rounds[0].date).toBeNull();
  });

  it('a result shows; a match not played has no score, not 0', () => {
    const played = { ...R16[0], ...done(2, 3) };
    const card = bracketCard([played, ...R16.slice(1)], meta);
    const [first, second] = card.rounds[0].cells;
    expect(first.status).toBe('final');
    expect(first.home).toMatchObject({ score: '2', winner: false });
    expect(first.away).toMatchObject({ score: '3', winner: true });
    expect(second.home.score).toBeNull();
    expect(card.phase).toBe('live');
  });

  it('names the champion once the final is decided', () => {
    const final = m(1, 'final', T[0], T[1], done(0, 2));
    const card = bracketCard([final], meta);
    expect(card.champion).toBe('Team 2');
    expect(card.phase).toBe('complete');
  });

  it('carries the club crest', () => {
    const card = bracketCard(
      [m(1, 'final', team(1, 'IFA', 'http://crest/ifa.png'), T[1])],
      meta
    );
    expect(card.rounds[0].cells[0].home.logoUrl).toBe('http://crest/ifa.png');
    expect(card.rounds[0].cells[0].away.logoUrl).toBeNull();
  });

  it('drops an Unknown age group', () => {
    expect(bracketCard(R16, { ...meta, ageGroup: 'Unknown' }).ageGroup).toBe(
      null
    );
  });
});
