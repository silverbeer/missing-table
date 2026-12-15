import { describe, expect, it } from 'vitest';
import {
  fieldOf,
  groupFinish,
  opponentInitials,
  ordinal,
  recordFormat,
  rowDensity,
  scheduleEyebrow,
  schedulePhase,
  scheduleRecord,
  scheduleRows,
  teamGroup,
  teamResult,
  topScorers,
} from '@/utils/festSchedule';

const REVS = 29;
const team = (id, name) => ({ id, name });
const club = logo => ({ id: 1, name: 'c', logo_url: logo });

const match = (id, home, away, kickoff, extra = {}) => ({
  id,
  match_date: kickoff.slice(0, 10),
  scheduled_kickoff: kickoff,
  match_status: 'scheduled',
  home_score: null,
  away_score: null,
  home_penalty_score: null,
  away_penalty_score: null,
  tournament_group: 'Showcase · Group 4',
  tournament_round: 'group_stage',
  home_team: home,
  away_team: away,
  home_team_club: club(`https://x/${home.id}.png`),
  away_team_club: club(null),
  ...extra,
});
const final = (m, hs, as, extra = {}) => ({
  ...m,
  match_status: 'completed',
  home_score: hs,
  away_score: as,
  ...extra,
});

const revs = team(REVS, 'New England Revolution');
const nsh = team(482, 'Nashville SC');
const min = team(10, 'Minnesota United FC');
const rsl = team(11, 'Real Salt Lake');

// Out of order on purpose: rows sort by kickoff.
const fixtures = () => [
  match(3, revs, rsl, '2026-12-10T18:30:00Z'),
  match(1, revs, nsh, '2026-12-08T22:15:00Z'),
  match(2, min, revs, '2026-12-09T17:45:00Z'),
];

describe('opponentInitials', () => {
  it('drops club suffixes', () => {
    expect(opponentInitials('Minnesota United FC')).toBe('MU');
    expect(opponentInitials('Real Salt Lake')).toBe('RSL');
    expect(opponentInitials('Nashville SC')).toBe('NAS');
  });
  it('is ? with no name', () => {
    expect(opponentInitials('')).toBe('?');
  });
});

describe('teamResult', () => {
  it('reads from the team side, own goals first', () => {
    const away = final(match(2, min, revs, '2026-12-09T17:45:00Z'), 1, 3);
    expect(teamResult(away, REVS)).toMatchObject({
      letter: 'W',
      score: '3–1',
      pens: null,
    });
  });
  it('a group draw that went to a shootout is still a draw', () => {
    const g = final(match(8, revs, nsh, '2026-12-12T18:00:00Z'), 1, 1, {
      home_penalty_score: 4,
      away_penalty_score: 3,
    });
    expect(teamResult(g, REVS)).toMatchObject({ letter: 'D', pens: null });
  });
  it('decides a level knockout on penalties', () => {
    const ko = final(match(9, revs, nsh, '2026-12-12T18:00:00Z'), 1, 1, {
      tournament_round: 'round_of_16',
      home_penalty_score: 3,
      away_penalty_score: 4,
    });
    expect(teamResult(ko, REVS)).toMatchObject({
      letter: 'L',
      score: '1–1',
      pens: '3–4 pens',
    });
  });
  it('is null for an unplayed match', () => {
    expect(teamResult(fixtures()[0], REVS)).toBeNull();
  });
  it('a completed match with no score is not a result', () => {
    const m = { ...fixtures()[0], match_status: 'completed' };
    expect(teamResult(m, REVS)).toBeNull();
  });
});

describe('scheduleRows', () => {
  it('sorts by kickoff and marks home and away', () => {
    const rows = scheduleRows(fixtures(), REVS);
    expect(rows.map(r => r.id)).toEqual([1, 2, 3]);
    expect(rows.map(r => r.vs)).toEqual(['VS', '@', 'VS']);
    expect(rows[1].opponent.name).toBe('Minnesota United FC');
  });

  it('shows kickoff in the venue time zone', () => {
    const rows = scheduleRows(fixtures(), REVS, 'Phoenix, AZ');
    expect(rows[0]).toMatchObject({
      day: 'TUE',
      date: 'DEC 8',
      time: '3:15PM',
    });
  });

  it('takes the opponent crest, not the team own', () => {
    const rows = scheduleRows(fixtures(), REVS);
    // Revs at home: the opponent is the away side, which has no logo.
    expect(rows[0].opponent.logoUrl).toBeNull();
    // Revs away: the opponent is the home side.
    expect(rows[1].opponent.logoUrl).toBe('https://x/10.png');
  });

  it('marks the next match only once something has been played', () => {
    expect(scheduleRows(fixtures(), REVS).some(r => r.isNext)).toBe(false);
    const ms = fixtures();
    ms[1] = final(ms[1], 2, 1);
    const rows = scheduleRows(ms, REVS);
    expect(rows.find(r => r.isNext).id).toBe(2);
  });

  it('labels knockout rounds, not group games', () => {
    const ko = match(9, revs, nsh, '2026-12-12T18:00:00Z', {
      tournament_round: 'round_of_16',
      stage_label: 'Round of 16',
    });
    const rows = scheduleRows([...fixtures(), ko], REVS);
    expect(rows.map(r => r.stage)).toEqual([null, null, null, 'Round of 16']);
  });

  it('leaves out matches the team is not in', () => {
    const other = match(99, nsh, rsl, '2026-12-08T10:00:00Z');
    expect(scheduleRows([...fixtures(), other], REVS)).toHaveLength(3);
  });
});

describe('phase, record and eyebrow', () => {
  it('preview with no results', () => {
    const rows = scheduleRows(fixtures(), REVS);
    expect(schedulePhase(rows)).toBe('preview');
    expect(scheduleEyebrow('preview', rows)).toBe('Fest schedule');
  });

  it('progress counts only final matches', () => {
    const ms = fixtures();
    ms[1] = final(ms[1], 2, 1);
    ms[2] = { ...ms[2], match_status: 'live', home_score: 0, away_score: 0 };
    const rows = scheduleRows(ms, REVS);
    expect(schedulePhase(rows)).toBe('progress');
    expect(scheduleRecord(rows)).toEqual({
      w: 1,
      d: 0,
      l: 0,
      gf: 2,
      ga: 1,
      played: 1,
    });
    expect(rows.find(r => r.id === 2).status).toBe('live');
    expect(scheduleEyebrow('progress', rows)).toBe('Fest so far · 1 of 3');
  });

  it('recap once every match is final', () => {
    const [a, b, c] = fixtures();
    const rows = scheduleRows(
      [final(a, 3, 0), final(b, 2, 1), final(c, 1, 1)],
      REVS
    );
    expect(schedulePhase(rows)).toBe('recap');
    expect(scheduleRecord(rows)).toMatchObject({
      w: 2,
      d: 1,
      l: 0,
      gf: 6,
      ga: 2,
    });
  });
});

describe('groupFinish', () => {
  const g = () => {
    const [a, b, c] = fixtures();
    return [
      final(a, 3, 0),
      final(b, 2, 1),
      final(c, 0, 0),
      final(match(4, nsh, rsl, '2026-12-09T10:00:00Z'), 1, 0),
    ];
  };
  it('ranks by points, goal difference, goals', () => {
    expect(groupFinish(g(), REVS)).toEqual({ position: 1, size: 4 });
    expect(groupFinish(g(), 482)).toEqual({ position: 2, size: 4 });
  });
  it('is null while any group match is unplayed', () => {
    const ms = g();
    ms[3] = { ...ms[3], match_status: 'scheduled' };
    expect(groupFinish(ms, REVS)).toBeNull();
  });
  it('is null for a team not in the group', () => {
    expect(groupFinish(g(), 12345)).toBeNull();
  });
});

describe('teamGroup', () => {
  it('is the group of the team group-stage matches', () => {
    expect(teamGroup(fixtures(), REVS)).toBe('Showcase · Group 4');
  });
  it('is null with no group', () => {
    const ms = fixtures().map(m => ({ ...m, tournament_group: null }));
    expect(teamGroup(ms, REVS)).toBeNull();
  });
});

describe('topScorers', () => {
  const goal = (team_id, player_id, player_name) => ({
    event_type: 'goal',
    team_id,
    player_id,
    player_name,
  });
  it('is null when no goal was logged: absent, never an empty list', () => {
    expect(topScorers([], REVS)).toBeNull();
    expect(topScorers([goal(482, 1, 'Other')], REVS)).toBeNull();
  });
  it('counts the team goals per player, most first', () => {
    const out = topScorers(
      [
        goal(REVS, 7, 'Avery'),
        goal(REVS, 9, 'Blake'),
        goal(REVS, 7, 'Avery'),
        goal(482, 1, 'Other'),
        { event_type: 'yellow_card', team_id: REVS, player_id: 9 },
      ],
      REVS
    );
    expect(out).toEqual([
      { name: 'Avery', goals: 2 },
      { name: 'Blake', goals: 1 },
    ]);
  });
});

describe('fieldOf', () => {
  it('takes the field from a venue line', () => {
    expect(fieldOf('Arizona Athletic Grounds - Field 20')).toBe('Field 20');
    expect(fieldOf('Reach 11 · Field 3')).toBe('Field 3');
  });
  it('is null without one', () => {
    expect(fieldOf('Arizona Athletic Grounds')).toBeNull();
    expect(fieldOf(null)).toBeNull();
  });
});

describe('helpers', () => {
  it('ordinal', () => {
    expect([1, 2, 3, 4, 11, 22].map(ordinal)).toEqual([
      '1st',
      '2nd',
      '3rd',
      '4th',
      '11th',
      '22nd',
    ]);
  });
  it('rowDensity', () => {
    expect([3, 4, 5, 6, 7].map(rowDensity)).toEqual([
      'roomy',
      'roomy',
      'compact',
      'compact',
      'tight',
    ]);
  });
});

// SB-2122: at MLS NEXT Fest a level Showcase match goes straight to PKs, worth
// 2 to the winner and 1 to the loser. The API flags every row of such a
// tournament with tournament_shootout_points. Real case: Bayside FC 1–1 FC
// Delco, 5–4 on penalties (match 12540, Showcase · Group 6).
describe('a tournament that scores shootouts (SB-2122)', () => {
  const bayside = team(501, 'Bayside FC');
  const delco = team(502, 'FC Delco');
  const fest = { tournament_shootout_points: true };
  const showcase = (id, home, away, kickoff, hs, as, extra = {}) =>
    final(
      match(id, home, away, kickoff, {
        tournament_group: 'Showcase · Group 6',
        ...fest,
      }),
      hs,
      as,
      extra
    );
  const bayVsDelco = showcase(
    12540,
    bayside,
    delco,
    '2026-12-05T17:00:00Z',
    1,
    1,
    { home_penalty_score: 5, away_penalty_score: 4 }
  );

  it('a level group match with both PKs is a W or an L, said "PK"', () => {
    expect(teamResult(bayVsDelco, 501)).toMatchObject({
      letter: 'W',
      score: '1–1',
      pens: '5–4 pens',
      shootoutPoints: true,
    });
    expect(teamResult(bayVsDelco, 502)).toMatchObject({
      letter: 'L',
      score: '1–1',
      pens: '4–5 pens',
    });
  });

  it('a level match with no shootout recorded is a draw', () => {
    const draw = showcase(12541, bayside, delco, '2026-12-06T17:00:00Z', 0, 0);
    expect(teamResult(draw, 501)).toMatchObject({ letter: 'D', pens: null });
  });

  it('the record is W-L when there is no draw: "2-0"', () => {
    const other = showcase(
      12542,
      team(503, 'Third FC'),
      bayside,
      '2026-12-06T17:00:00Z',
      0,
      2
    );
    const rows = scheduleRows([bayVsDelco, other], 501);
    const record = scheduleRecord(rows);
    expect(record).toMatchObject({ w: 2, d: 0, l: 0 });
    expect(recordFormat(record, rows)).toEqual({
      text: '2-0',
      label: 'W · L',
    });
  });

  it('keeps the D column once there is a draw', () => {
    const draw = showcase(12541, bayside, delco, '2026-12-06T17:00:00Z', 0, 0);
    const rows = scheduleRows([bayVsDelco, draw], 501);
    expect(recordFormat(scheduleRecord(rows), rows)).toEqual({
      text: '1-1-0',
      label: 'W · D · L',
    });
  });

  it('without the flag the same match is a draw and the record W-D-L', () => {
    const unflagged = { ...bayVsDelco, tournament_shootout_points: false };
    expect(teamResult(unflagged, 501)).toMatchObject({
      letter: 'D',
      pens: null,
      shootoutPoints: false,
    });
    const rows = scheduleRows([unflagged], 501);
    expect(recordFormat(scheduleRecord(rows), rows)).toEqual({
      text: '0-1-0',
      label: 'W · D · L',
    });
  });

  it('a group finish scores the shootout 2 / 1', () => {
    const third = team(503, 'Third FC');
    const group = [
      bayVsDelco,
      showcase(2, delco, third, '2026-12-06T17:00:00Z', 2, 0),
      showcase(3, bayside, third, '2026-12-07T17:00:00Z', 1, 0),
    ];
    // Bayside 2 + 3 = 5, Delco 1 + 3 = 4: Bayside first. Scored as a plain
    // draw both would have 4, and Delco's goal difference would win it.
    expect(groupFinish(group, 501)).toEqual({ position: 1, size: 3 });
    const plain = group.map(m => ({ ...m, tournament_shootout_points: false }));
    expect(groupFinish(plain, 502)).toEqual({ position: 1, size: 3 });
  });
});
