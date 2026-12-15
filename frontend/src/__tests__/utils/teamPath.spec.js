import { describe, expect, it } from 'vitest';
import {
  bracketName,
  groupBlock,
  ladder,
  pathOutcome,
  teamPath,
} from '@/utils/teamPath';

const NE = 29;
const team = (id, name) => ({ id, name });
const ne = team(NE, 'New England Revolution');
const aus = team(1, 'Austin FC');
const van = team(2, 'Vancouver Whitecaps FC');
const csa = team(3, 'Cedar Stars Academy Bergen');
const la = team(4, 'LA Galaxy');
const rsl = team(5, 'Real Salt Lake');
const orl = team(6, 'Orlando City SC');

let nextId = 1;
const match = (
  home,
  away,
  kickoff,
  round,
  group,
  score = null,
  extra = {}
) => ({
  id: nextId++,
  match_date: kickoff.slice(0, 10),
  scheduled_kickoff: kickoff,
  match_status: score ? 'completed' : 'scheduled',
  home_score: score ? score[0] : null,
  away_score: score ? score[1] : null,
  home_penalty_score: null,
  away_penalty_score: null,
  tournament_round: round,
  tournament_group: group,
  location: 'IMG Academy - Field 4',
  home_team: home,
  away_team: away,
  home_team_club: { logo_url: `https://x/${home.id}.png` },
  away_team_club: { logo_url: null },
  ...extra,
});

// The New England Revolution U15 GA Cup, as it is in MT.
const groupGames = () => [
  match(ne, aus, '2026-03-27T15:30:00Z', 'group_stage', 'Group C', [1, 1]),
  match(ne, van, '2026-03-28T15:30:00Z', 'group_stage', 'Group C', [2, 1]),
  match(csa, ne, '2026-03-29T15:30:00Z', 'group_stage', 'Group C', [2, 1]),
];
const r16 = score =>
  match(
    ne,
    la,
    '2026-03-31T13:30:00Z',
    'round_of_16',
    'Premier Playoff',
    score
  );

describe('groupBlock', () => {
  it('has the group, the record and each game in order', () => {
    const g = groupBlock([...groupGames(), r16([0, 1])], NE);
    expect(g.name).toBe('Group C');
    expect(g.record).toBe('1-1-1');
    expect(g.games.map(x => x.result.letter)).toEqual(['D', 'W', 'L']);
    expect(g.games.map(x => x.vs)).toEqual(['VS', 'VS', '@']);
  });
  it('a group draw decided by a shootout stays a draw', () => {
    const games = groupGames();
    games[0] = { ...games[0], home_penalty_score: 5, away_penalty_score: 4 };
    const g = groupBlock(games, NE);
    expect(g.record).toBe('1-1-1');
    expect(g.games[0].result.letter).toBe('D');
  });

  it('leaves unplayed games out of the record', () => {
    const games = groupGames();
    games[2] = {
      ...games[2],
      match_status: 'scheduled',
      home_score: null,
      away_score: null,
    };
    const g = groupBlock(games, NE);
    expect(g.record).toBe('1-1-0');
    expect(g.games[2].result).toBeNull();
  });
  it('is null with no group games', () => {
    expect(groupBlock([r16([0, 1])], NE)).toBeNull();
  });
});

describe('ladder', () => {
  it('runs from the first knockout round to the final', () => {
    const rungs = ladder([...groupGames(), r16([0, 1])], NE);
    expect(rungs.map(r => r.label)).toEqual(['R16', 'QF', 'SF', 'FINAL']);
  });

  it('marks a loss and every round after it dead', () => {
    const rungs = ladder([r16([0, 1])], NE);
    expect(rungs.map(r => r.state)).toEqual(['lost', 'dead', 'dead', 'dead']);
    expect(rungs[0].result.score).toBe('0–1');
    expect(rungs[0].opponent.name).toBe('LA Galaxy');
  });

  it('marks the next scheduled round and leaves the rest to come', () => {
    const qf = match(
      ne,
      rsl,
      '2026-04-02T14:00:00Z',
      'quarterfinal',
      'Premier Playoff'
    );
    const rungs = ladder([r16([2, 0]), qf], NE, 'Bradenton, FL');
    expect(rungs.map(r => r.state)).toEqual([
      'won',
      'next',
      'future',
      'future',
    ]);
    expect(rungs[1]).toMatchObject({
      day: 'THU',
      date: 'APR 2',
      time: '10:00AM',
      field: 'Field 4',
    });
  });

  it('starts at the round of 32 when the team played one', () => {
    const r32 = match(
      ne,
      aus,
      '2026-03-30T13:30:00Z',
      'round_of_32',
      'Championship',
      [1, 0]
    );
    expect(ladder([r32], NE).map(r => r.label)).toEqual([
      'R32',
      'R16',
      'QF',
      'SF',
      'FINAL',
    ]);
  });

  it('decides a level knockout on penalties', () => {
    const sf = match(
      ne,
      la,
      '2026-04-03T14:00:00Z',
      'semifinal',
      'Championship',
      [1, 1],
      {
        home_penalty_score: 4,
        away_penalty_score: 2,
      }
    );
    const rung = ladder([sf], NE)[0];
    expect(rung.state).toBe('won');
    expect(rung.result.pens).toBe('4–2 pens');
  });

  it('puts a third-place game before the final', () => {
    const sf = match(
      ne,
      la,
      '2026-04-03T14:00:00Z',
      'semifinal',
      'Championship',
      [0, 1]
    );
    const third = match(
      ne,
      rsl,
      '2026-04-04T12:00:00Z',
      'third_place',
      'Championship',
      [2, 0]
    );
    const rungs = ladder([sf, third], NE);
    expect(rungs.map(r => r.label)).toEqual(['SF', '3RD', 'FINAL']);
    expect(rungs.map(r => r.state)).toEqual(['lost', 'won', 'dead']);
  });

  it('is empty with no knockout games', () => {
    expect(ladder(groupGames(), NE)).toEqual([]);
  });
});

describe('pathOutcome and teamPath', () => {
  it('knocked out in the round of 16', () => {
    const p = teamPath([...groupGames(), r16([0, 1])], NE);
    expect(p).toMatchObject({
      outcome: 'out',
      banner: 'OUT IN THE ROUND OF 16',
      eyebrow: 'KNOCKED OUT',
      bracket: 'Premier Playoff',
    });
  });

  it('still alive after a win', () => {
    const p = teamPath([...groupGames(), r16([2, 0])], NE);
    expect(p).toMatchObject({
      outcome: 'alive',
      banner: 'INTO THE QUARTER-FINALS',
    });
  });

  it('into the round of 16 before it is played', () => {
    expect(teamPath([...groupGames(), r16(null)], NE).banner).toBe(
      'INTO THE ROUND OF 16'
    );
  });

  it('champions, runners-up and into the final', () => {
    const path = finalScore => [
      r16([2, 0]),
      match(ne, rsl, '2026-04-02T14:00:00Z', 'quarterfinal', 'C', [3, 1]),
      match(ne, la, '2026-04-03T14:00:00Z', 'semifinal', 'C', [2, 1]),
      match(orl, ne, '2026-04-04T14:00:00Z', 'final', 'C', finalScore),
    ];
    expect(teamPath(path([1, 2]), NE).outcome).toBe('champion');
    expect(teamPath(path([2, 1]), NE).banner).toBe('RUNNERS-UP');
    expect(teamPath(path(null), NE).banner).toBe('INTO THE FINAL');
  });

  it('third place after a semifinal loss', () => {
    const sf = match(ne, la, '2026-04-03T14:00:00Z', 'semifinal', 'C', [0, 1]);
    const third = match(
      ne,
      rsl,
      '2026-04-04T12:00:00Z',
      'third_place',
      'C',
      [2, 0]
    );
    expect(teamPath([sf, third], NE).banner).toBe('THIRD PLACE');
  });

  it('group stage only', () => {
    const p = teamPath(groupGames(), NE);
    expect(p).toMatchObject({
      outcome: 'group',
      banner: 'GROUP STAGE · 1-1-1',
    });
    expect(p.rungs).toEqual([]);
    expect(pathOutcome([], null).banner).toBe('GROUP STAGE');
  });

  it('bracket name is null without a knockout group', () => {
    expect(bracketName(groupGames(), NE)).toBeNull();
  });
});
