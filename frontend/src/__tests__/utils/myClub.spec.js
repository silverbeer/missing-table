import { describe, it, expect } from 'vitest';
import {
  chooseTeam,
  lastFive,
  nextMatch,
  nextMatchLabel,
  squadByLine,
} from '@/utils/myClub';

const age = (id, name, squad_size = 0) => ({
  id,
  name,
  squad_size,
  conferences: [],
});
const HG = {
  id: 19,
  name: 'IFA',
  age_groups: [age(1, 'U13'), age(3, 'U15', 20)],
};
const AD = {
  id: 123,
  name: 'IFA Academy',
  age_groups: [age(1, 'U13'), age(2, 'U14')],
};
const ids = ({ team, ageGroup }) => [team?.id ?? null, ageGroup?.id ?? null];

describe('chooseTeam', () => {
  it('opens what the address names', () => {
    expect(ids(chooseTeam([HG, AD], { teamId: 123, ageGroupId: 2 }))).toEqual([
      123, 2,
    ]);
  });
  it('opens the viewer’s own team and age group', () => {
    const own = [{ team_id: 123, age_group_id: 2 }];
    expect(ids(chooseTeam([HG, AD], {}, own))).toEqual([123, 2]);
  });
  it('otherwise opens where there is a squad', () => {
    expect(ids(chooseTeam([AD, HG]))).toEqual([19, 3]);
  });
  it('opens the first team when no team has a squad', () => {
    expect(ids(chooseTeam([AD]))).toEqual([123, 1]);
  });
  it('ignores a team outside the club and an age group the team lacks', () => {
    expect(ids(chooseTeam([HG, AD], { teamId: 999, ageGroupId: 2 }))).toEqual([
      19, 3,
    ]);
  });
  it('copes with no teams and no age groups', () => {
    expect(ids(chooseTeam([]))).toEqual([null, null]);
    expect(ids(chooseTeam([{ id: 5, age_groups: [] }]))).toEqual([5, null]);
  });
});

describe('squadByLine', () => {
  it('groups by first position, and keeps players with none', () => {
    const groups = squadByLine([
      { number: 1, positions: ['GK'] },
      { number: 2, positions: '["RWB","CM"]' },
      { number: 3, positions: [] },
    ]);
    expect(groups.map(g => [g.title, g.players.map(p => p.number)])).toEqual([
      ['Goalkeepers', [1]],
      ['Defenders', [2]],
      ['Position not set', [3]],
    ]);
  });
  it('has no heading when nobody has a position', () => {
    expect(squadByLine([{ number: 3, positions: [] }])[0].title).toBeNull();
  });
  it('is empty for no squad', () => {
    expect(squadByLine(null)).toEqual([]);
  });
});

const match = (id, match_date, over = {}) => ({
  id,
  match_date,
  match_status: 'completed',
  home_team_id: 19,
  away_team_id: 50 + id,
  home_team_name: 'IFA',
  away_team_name: `Opponent ${id}`,
  home_score: 1,
  away_score: 0,
  ...over,
});
const NOW = new Date(2026, 11, 19, 9);

describe('nextMatch', () => {
  const soon = match(2, '2026-12-22', { match_status: 'scheduled' });
  it('finds the next one to play, and says who and where', () => {
    const next = nextMatch(
      [
        match(3, '2027-01-09', { match_status: 'scheduled' }),
        soon,
        match(1, '2026-12-12'),
      ],
      19,
      NOW
    );
    expect(next).toMatchObject({ id: 2, home: true, live: false });
    expect(next.opponent.name).toBe('Opponent 2');
    expect(nextMatchLabel(next, NOW)).toBe('Next match, in 3 days');
  });
  it('puts a live match first', () => {
    const next = nextMatch(
      [soon, match(4, '2026-12-19', { match_status: 'live' })],
      19,
      NOW
    );
    expect(next.id).toBe(4);
    expect(nextMatchLabel(next, NOW)).toBe('Live now');
  });
  it('skips old fixtures nobody scored, and postponed ones', () => {
    expect(
      nextMatch(
        [
          match(5, '2026-12-01', { match_status: 'scheduled' }),
          match(6, '2026-12-30', { match_status: 'postponed' }),
        ],
        19,
        NOW
      )
    ).toBeNull();
    expect(nextMatch(null, 19, NOW)).toBeNull();
  });
  it.each([
    ['2026-12-19', 'Next match, today'],
    ['2026-12-20', 'Next match, tomorrow'],
    ['2027-03-01', 'Next match'],
  ])('labels %s', (date, label) => {
    expect(nextMatchLabel({ date }, NOW)).toBe(label);
  });
});

describe('lastFive', () => {
  it('reads oldest first from this team’s side', () => {
    const away = match(2, '2026-11-02', { home_team_id: 52, away_team_id: 19 });
    const draw = match(3, '2026-11-03', { away_score: 1 });
    expect(
      lastFive([draw, away, match(1, '2026-11-01')], 19).map(f => f.result)
    ).toEqual(['W', 'L', 'D']);
  });
  it('keeps five, and never counts a match without a score', () => {
    const played = [1, 2, 3, 4, 5, 6].map(i => match(i, `2026-11-0${i}`));
    const form = lastFive(
      [...played, match(9, '2026-11-09', { home_score: null })],
      19
    );
    expect(form.map(f => f.id)).toEqual([2, 3, 4, 5, 6]);
  });
});
