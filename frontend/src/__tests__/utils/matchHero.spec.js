/**
 * matchHero.js — the match page's kickoff in venue time (SB-1906).
 */

import { describe, it, expect } from 'vitest';
import { heroKickoff } from '@/utils/matchHero';

// 22:15 UTC on Tue 8 Dec 2026: 3:15 PM in Arizona, 5:15 PM in New York.
const KICKOFF = '2026-12-08T22:15:00+00:00';
const fest = over => ({
  tournament_id: 9,
  tournament_location: 'Mesa, Arizona',
  scheduled_kickoff: KICKOFF,
  ...over,
});

describe('heroKickoff', () => {
  it('leads with venue time and adds the viewer’s clock when it differs', () => {
    expect(heroKickoff(fest(), 'America/New_York')).toEqual({
      clock: '3:15 PM',
      zone: 'MST',
      yourTime: '5:15 PM',
    });
  });

  it('says nothing extra to a viewer in the venue’s zone', () => {
    expect(heroKickoff(fest(), 'America/Phoenix')).toEqual({
      clock: '3:15 PM',
      zone: null,
      yourTime: null,
    });
  });

  it('uses the viewer’s clock for a match outside a tournament', () => {
    const league = { scheduled_kickoff: KICKOFF, tournament_id: null };
    expect(heroKickoff(league, 'America/New_York')).toEqual({
      clock: '5:15 PM',
      zone: null,
      yourTime: null,
    });
  });

  it('falls back to the viewer’s clock when the venue zone is unknown', () => {
    expect(
      heroKickoff(
        fest({ tournament_location: 'Somewhere' }),
        'America/New_York'
      )
    ).toEqual({ clock: '5:15 PM', zone: null, yourTime: null });
  });

  it('is null with no kickoff, or an unreadable one', () => {
    expect(heroKickoff(fest({ scheduled_kickoff: null }))).toBe(null);
    expect(heroKickoff(fest({ scheduled_kickoff: 'soon' }))).toBe(null);
    expect(heroKickoff(null)).toBe(null);
  });
});
