import { describe, it, expect } from 'vitest';
import {
  CLUB_DAY_MAX_ROWS,
  clubDayLabel,
  clubDayRows,
  clubDaySchedule,
  clubDaySections,
  clubFromTeam,
  clubSide,
} from '@/utils/clubDay';

const IFA = { id: 44, name: 'IFA', logo_url: null };
const club = (id, name) => ({ id, name, logo_url: `https://x/${id}.png` });

// A scraped row: no scores until the result is in, no user data.
let nextId = 1;
const match = ({
  age = 'U15',
  home = { id: 1, name: 'IFA' },
  away = { id: 2, name: 'Cedar Stars' },
  homeClub = IFA,
  awayClub = club(9, 'Cedar Stars'),
  kickoff = '2026-12-02T16:00:00Z',
  status = 'scheduled',
  score = null,
  stageKey = 'showcase',
  stageLabel = 'Showcase',
} = {}) => ({
  id: nextId++,
  match_date: '2026-12-02',
  scheduled_kickoff: kickoff,
  age_group: { id: 1, name: age },
  home_team: home,
  away_team: away,
  home_team_club: homeClub,
  away_team_club: awayClub,
  match_status: status,
  home_score: score ? score[0] : null,
  away_score: score ? score[1] : null,
  tournament_round: 'group_stage',
  stage_key: stageKey,
  stage_label: stageLabel,
});

describe('clubSide', () => {
  it('finds the club on either side, or both', () => {
    expect(clubSide(match(), 44)).toBe('home');
    expect(clubSide(match({ homeClub: club(9, 'X'), awayClub: IFA }), 44)).toBe(
      'away'
    );
    expect(clubSide(match({ awayClub: IFA }), 44)).toBe('both');
    expect(clubSide(match(), 99)).toBeNull();
  });
});

describe('clubDayRows', () => {
  it('orders by kickoff across ages, age where the date goes, stage on each row', () => {
    const rows = clubDayRows(
      [
        match({ age: 'U17', kickoff: '2026-12-02T18:00:00Z' }),
        match({
          age: 'U13',
          kickoff: '2026-12-02T15:00:00Z',
          homeClub: club(9, 'X'),
          awayClub: IFA,
          home: { id: 5, name: 'Rival' },
          away: { id: 3, name: 'IFA U13' },
        }),
      ],
      44,
      'Mesa, Arizona'
    );
    expect(rows.map(r => r.date)).toEqual(['U13', 'U17']);
    expect(rows[0]).toMatchObject({
      day: '',
      vs: '@',
      team: 'IFA U13',
      stage: 'Showcase',
    });
    expect(rows[0].opponent.name).toBe('Rival');
    expect(rows[0].time).toBeTruthy();
  });

  it('a scheduled match has no result, never 0–0', () => {
    const [row] = clubDayRows([match()], 44);
    expect(row.status).toBe('upcoming');
    expect(row.result).toBeNull();
  });

  it('a final match is a result from the club side; live is never a result', () => {
    const rows = clubDayRows(
      [
        match({
          status: 'completed',
          score: [1, 2],
          homeClub: club(9, 'X'),
          awayClub: IFA,
          home: { id: 5, name: 'R' },
          away: { id: 3, name: 'IFA' },
          kickoff: '2026-12-02T15:00:00Z',
        }),
        match({
          status: 'live',
          score: [0, 0],
          kickoff: '2026-12-02T17:00:00Z',
        }),
      ],
      44
    );
    expect(rows[0].status).toBe('final');
    expect(rows[0].result).toMatchObject({ letter: 'W', score: '2–1' });
    expect(rows[1].status).toBe('live');
    expect(rows[1].isNext).toBe(true);
  });

  it('two of the club’s own teams meeting has a score but no W/D/L, and no record', () => {
    const rows = clubDayRows(
      [match({ awayClub: IFA, status: 'completed', score: [3, 1] })],
      44
    );
    expect(rows[0].result.letter).toBe('');
    expect(clubDaySchedule(rows, IFA, '2026-12-02').record.played).toBe(0);
  });
});

describe('clubDaySections', () => {
  it('one unheaded section for a one-stage day', () => {
    const rows = clubDayRows([match(), match()], 44);
    const s = clubDaySections(rows);
    expect(s).toHaveLength(1);
    expect(s[0].label).toBeNull();
  });

  it('a header per stage when the day has several, in first-kickoff order', () => {
    const rows = clubDayRows(
      [
        match({
          stageKey: 'ad_cup',
          stageLabel: 'AD Cup',
          kickoff: '2026-12-02T19:00:00Z',
        }),
        match({ kickoff: '2026-12-02T15:00:00Z' }),
        match({
          stageKey: 'ga_cup_qualifier',
          stageLabel: 'GA Cup Qualifier',
          kickoff: '2026-12-02T16:00:00Z',
        }),
      ],
      44
    );
    expect(clubDaySections(rows).map(s => s.label)).toEqual([
      'Showcase',
      'GA Cup Qualifier',
      'AD Cup',
    ]);
  });
});

describe('clubDaySchedule', () => {
  const day = (n, over = {}) =>
    clubDayRows(
      Array.from({ length: n }, (_, i) =>
        match({
          kickoff: `2026-12-02T${String(10 + i).padStart(2, '0')}:00:00Z`,
          ...over,
        })
      ),
      44
    );

  it.each([
    [1, 1, 0, 'roomy'],
    [4, 4, 0, 'roomy'],
    [7, 7, 0, 'tight'],
    [CLUB_DAY_MAX_ROWS, CLUB_DAY_MAX_ROWS, 0, 'tight'],
    [9, CLUB_DAY_MAX_ROWS - 1, 2, 'tight'],
  ])('%i matches: %i rows, %i more', (n, shown, more, density) => {
    const s = clubDaySchedule(day(n), IFA, '2026-12-02');
    expect(s.rows).toHaveLength(shown);
    expect(s.more).toBe(more);
    expect(s.density).toBe(density);
  });

  it('phases: preview, progress, recap', () => {
    expect(clubDaySchedule(day(2), IFA, '2026-12-02')).toMatchObject({
      phase: 'preview',
      eyebrow: 'Match day · 2 matches',
    });
    const mixed = clubDayRows(
      [
        match({
          status: 'completed',
          score: [2, 0],
          kickoff: '2026-12-02T10:00:00Z',
        }),
        match({ kickoff: '2026-12-02T12:00:00Z' }),
      ],
      44
    );
    expect(clubDaySchedule(mixed, IFA, '2026-12-02')).toMatchObject({
      phase: 'progress',
      eyebrow: 'Day so far · 1 of 2',
    });
    expect(
      clubDaySchedule(
        day(2, { status: 'completed', score: [1, 1] }),
        IFA,
        '2026-12-02'
      )
    ).toMatchObject({
      phase: 'recap',
      eyebrow: 'Day results',
    });
  });

  it('the day stands in the pill; a club without a crest gets initials', () => {
    const s = clubDaySchedule(
      day(1),
      { id: 44, name: 'Intercontinental Football Academy', logo_url: null },
      '2026-12-02'
    );
    expect(s.ageGroup).toBe('WED DEC 2');
    expect(s.teamLogoUrl).toBeNull();
    expect(s.teamInitials).toBe('IFA');
  });
});

describe('clubDayLabel / clubFromTeam', () => {
  it('labels a day without a time zone shift', () => {
    expect(clubDayLabel('2026-12-13')).toBe('SUN DEC 13');
  });
  it('reads a search result’s club; none without a club id', () => {
    expect(
      clubFromTeam({ team_id: 1, club_id: 44, club_name: 'IFA', logo_url: 'l' })
    ).toEqual({ id: 44, name: 'IFA', logo_url: 'l' });
    expect(clubFromTeam({ team_id: 1 })).toBeNull();
  });
});

// SB-1968: IFA fields three U17 teams at Fest — IFA (Homegrown), IFA Academy
// and IFA West (Academy). Each row says which team played, and in which
// league's showcase.
describe('clubDayRows: which of the club’s teams', () => {
  const ifaClub = { id: 1, name: 'IFA', logo_url: null };
  const day = [
    {
      ...match({ home: { id: 10, name: 'IFA' }, homeClub: ifaClub }),
      home_team_league: 'Homegrown',
      away_team_league: 'Homegrown',
    },
    {
      ...match({
        home: { id: 20, name: 'Queen City Mutiny FC Academy' },
        homeClub: club(300, 'Queen City'),
        away: { id: 11, name: 'IFA Academy' },
        awayClub: ifaClub,
        kickoff: '2026-12-02T17:00:00Z',
      }),
      home_team_league: 'Academy',
      away_team_league: 'Academy',
    },
    {
      ...match({
        home: { id: 12, name: 'IFA West' },
        homeClub: ifaClub,
        kickoff: '2026-12-02T18:00:00Z',
      }),
      home_team_league: 'Academy',
      away_team_league: null,
    },
  ];

  it('labels each row with the team and its league’s stage', () => {
    const rows = clubDayRows(day, 1);
    expect(rows.map(r => r.label)).toEqual([
      'IFA · HG Showcase',
      'IFA Academy · AD Showcase',
      'IFA West · AD Showcase',
    ]);
    expect(rows.map(r => r.league)).toEqual(['HG', 'AD', 'AD']);
  });

  it('a team in no league (or both) keeps the plain stage', () => {
    const [row] = clubDayRows([{ ...day[0], home_team_league: null }], 1);
    expect(row.stageLine).toBe('Showcase');
    expect(row.label).toBe('IFA · Showcase');
  });

  it('the league is the club’s side, not the opponent’s', () => {
    const [row] = clubDayRows(
      [{ ...day[1], home_team_league: 'Homegrown' }],
      1
    );
    expect(row.league).toBe('AD');
  });
});
