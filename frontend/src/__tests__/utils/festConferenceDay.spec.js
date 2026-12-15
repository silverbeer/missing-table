/**
 * A conference's Fest day card model (SB-2102).
 */
import { describe, it, expect } from 'vitest';
import {
  CONFERENCE_DAY_MAX_ROWS,
  conferenceDayCard,
  conferenceDayLabel,
  conferenceDayRows,
} from '@/utils/festConferenceDay';

const m = (id, extra = {}) => ({
  id,
  home_team: { id: id * 10, name: `Home ${id}` },
  away_team: { id: id * 10 + 1, name: `Away ${id}` },
  home_team_conference_ids: [7],
  away_team_conference_ids: [],
  match_status: 'scheduled',
  scheduled_kickoff: `2026-12-05T${String(10 + id).padStart(2, '0')}:00:00Z`,
  match_date: '2026-12-05',
  home_score: null,
  away_score: null,
  ...extra,
});

const ANCHOR = {
  age_group_name: 'U15',
  tournament_round: 'showcase',
  tournament_group: 'Fest - Showcase',
  match_date: '2026-12-05',
};

describe('conferenceDayRows', () => {
  it('lights the sides in the conference', () => {
    const [row] = conferenceDayRows([m(1)], 7);
    expect(row.home.ours).toBe(true);
    expect(row.away.ours).toBe(false);
  });

  it('an absent score is no score, never 0–0', () => {
    const [row] = conferenceDayRows([m(1, { match_status: 'completed' })], 7);
    expect(row.score).toBeNull();
    expect(row.status).toBe('upcoming');
  });

  it('a 0–0 is a score', () => {
    const [row] = conferenceDayRows(
      [m(1, { match_status: 'completed', home_score: 0, away_score: 0 })],
      7
    );
    expect(row.score).toBe('0–0');
    expect(row.status).toBe('final');
  });

  it('kickoff order', () => {
    const rows = conferenceDayRows([m(3), m(1), m(2)], 7);
    expect(rows.map(r => r.id)).toEqual([1, 2, 3]);
  });

  it('carries penalties with the score', () => {
    const [row] = conferenceDayRows(
      [
        m(1, {
          match_status: 'completed',
          home_score: 1,
          away_score: 1,
          home_penalty_score: 4,
          away_penalty_score: 3,
        }),
      ],
      7
    );
    expect(row.pens).toBe('4–3 pens');
  });

  it('says "PK" where the tournament scores shootouts (SB-2122)', () => {
    const [row] = conferenceDayRows(
      [
        m(1, {
          match_status: 'completed',
          home_score: 1,
          away_score: 1,
          home_penalty_score: 5,
          away_penalty_score: 4,
          tournament_shootout_points: true,
        }),
      ],
      7
    );
    expect(row.score).toBe('1–1');
    expect(row.pens).toBe('5–4 pens');
  });
});

describe('conferenceDayCard', () => {
  it('names the conference, age group, stage and day', () => {
    const card = conferenceDayCard([m(1)], {
      conference: { id: 7, name: 'Northeast' },
      league: 'Homegrown',
      anchor: ANCHOR,
    });
    expect(card.conference).toBe('Northeast HG');
    expect(card.title).toBe('U15 · Showcase');
    expect(card.day).toBe('SAT DEC 5');
    expect(card.eyebrow).toBe('Schedule');
    expect(card.coverageText).toBeNull();
  });

  it('trims past the card and says how many more', () => {
    const many = Array.from({ length: CONFERENCE_DAY_MAX_ROWS + 3 }, (_, i) =>
      m(i + 1)
    );
    const card = conferenceDayCard(many, {
      conference: { id: 7, name: 'Northeast' },
      anchor: ANCHOR,
    });
    expect(card.rows).toHaveLength(CONFERENCE_DAY_MAX_ROWS - 1);
    expect(card.more).toBe(4);
  });

  it('results state how much of the day they cover', () => {
    const card = conferenceDayCard(
      [m(1, { match_status: 'completed', home_score: 2, away_score: 0 }), m(2)],
      {
        conference: { id: 7, name: 'Northeast' },
        anchor: ANCHOR,
        mode: 'result',
      }
    );
    expect(card.eyebrow).toBe('Results');
    expect(card.coverageText).toBe('1 of 2 matches played');
  });

  it('no matches, no card', () => {
    expect(conferenceDayCard([], { conference: { id: 7 } })).toBeNull();
  });

  it('a day label is a date, in no time zone', () => {
    expect(conferenceDayLabel('2026-12-05')).toBe('SAT DEC 5');
    expect(conferenceDayLabel(null)).toBe('');
  });
});
