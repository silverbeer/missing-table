/**
 * The Fest conference table Story's model (SB-2019).
 */
import { describe, it, expect } from 'vitest';
import {
  CONFERENCE_CARD_MAX_ROWS,
  conferenceCard,
  conferenceLeagueOf,
} from '@/utils/festConferenceCard';

const conf = (id, pts, extra = {}) => ({
  id,
  name: `Conference ${id}`,
  mp: 4,
  w: 2,
  d: 1,
  l: 1,
  gd: pts - 5,
  pts,
  ...extra,
});

describe('conferenceLeagueOf', () => {
  it("reads the team's own side's league", () => {
    const matches = [
      {
        home_team_id: 1,
        away_team_id: 2,
        home_team_league: 'Academy',
        away_team_league: 'Homegrown',
      },
    ];
    expect(conferenceLeagueOf(matches, 2)).toBe('homegrown');
    expect(conferenceLeagueOf(matches, 1)).toBe('academy');
  });

  it('is null for a team in neither league, or no matches', () => {
    expect(
      conferenceLeagueOf(
        [{ home_team_id: 1, away_team_id: 2, home_team_league: null }],
        1
      )
    ).toBeNull();
    expect(conferenceLeagueOf([], 1)).toBeNull();
  });
});

describe('conferenceCard', () => {
  const data = {
    conferences: [conf(10, 9), conf(11, 7), conf(12, 3)],
    team_conference_id: 11,
    coverage: { counted: 18, total: 40 },
  };

  it("ranks the conferences and lights the team's own", () => {
    const card = conferenceCard(data, { ageGroup: 'U15', league: 'homegrown' });
    expect(card.rows.map(r => r.rank)).toEqual([1, 2, 3]);
    expect(card.rows.find(r => r.ours).id).toBe(11);
    expect(card.oursName).toBe('Conference 11');
    expect(card.rows[0].gd).toBe('+4');
  });

  it('says HG or AD on the public card, never the full league name', () => {
    expect(
      conferenceCard(data, { ageGroup: 'U15', league: 'homegrown' }).title
    ).toBe('U15 HG Conferences');
    expect(
      conferenceCard(data, { ageGroup: 'U15', league: 'academy' }).title
    ).toBe('U15 AD Conferences');
  });

  it('states its denominator', () => {
    expect(
      conferenceCard(data, { league: 'homegrown' }).coverageText
    ).toContain('18 of 40');
  });

  it('is null when there is no table, or the team is not in it', () => {
    expect(conferenceCard({ conferences: [] }, {})).toBeNull();
    expect(
      conferenceCard({ ...data, team_conference_id: null }, {})
    ).toBeNull();
    expect(conferenceCard({ ...data, team_conference_id: 99 }, {})).toBeNull();
  });

  it('trims a long table but keeps the team in it', () => {
    const many = Array.from({ length: 15 }, (_, i) => conf(i + 1, 30 - i));
    const card = conferenceCard(
      { conferences: many, team_conference_id: 15 },
      {}
    );
    expect(card.rows).toHaveLength(CONFERENCE_CARD_MAX_ROWS);
    expect(card.rows.at(-1)).toMatchObject({ id: 15, rank: 15, ours: true });
  });

  // SB-2103: from the Conference page, an admin lights a chosen conference.
  it('lights a chosen conference over the team’s own', () => {
    const card = conferenceCard(
      { conferences: [conf(1, 9), conf(2, 6)], team_conference_id: 1 },
      { conferenceId: 2 }
    );
    expect(card.rows.find(r => r.ours).id).toBe(2);
    expect(card.oursName).toBe('Conference 2');
  });

  it('a chosen conference needs no team', () => {
    const card = conferenceCard(
      { conferences: [conf(1, 9)], team_conference_id: null },
      { conferenceId: 1, league: 'homegrown', allAges: true }
    );
    expect(card.title).toBe('All ages HG Conferences');
  });

  it('an unknown age is not all ages', () => {
    const card = conferenceCard(
      { conferences: [conf(1, 9)], team_conference_id: 1 },
      { ageGroup: null, league: 'homegrown' }
    );
    expect(card.title).toBe('HG Conferences');
  });
});
