/**
 * Club Day "Fixtures" card (SB-2034): the light second design.
 */
import { describe, it, expect, vi } from 'vitest';
import { config, mount } from '@vue/test-utils';

vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({}) }));
vi.mock('@zumer/snapdom', () => ({ snapdom: vi.fn() }));

import IgClubDayFixtures, {
  fixturesTitle,
  splitClock,
} from '@/components/ig/IgClubDayFixtures.vue';
import IgClubDayModal from '@/components/IgClubDayModal.vue';
import { clubDayRows, clubDaySchedule } from '@/utils/clubDay';

config.global.stubs = { teleport: true };

const IFA = { id: 44, name: 'IFA', logo_url: null };
let n = 1;
const match = (over = {}) => ({
  id: n++,
  match_date: '2026-12-06',
  scheduled_kickoff: `2026-12-06T${String(10 + n).padStart(2, '0')}:00:00Z`,
  age_group: { id: 1, name: 'U19' },
  home_team: { id: 1, name: 'IFA' },
  away_team: { id: 2, name: 'Baltimore Armour' },
  home_team_club: IFA,
  away_team_club: { id: 9, name: 'Baltimore Armour', logo_url: null },
  match_status: 'scheduled',
  home_score: null,
  away_score: null,
  stage_key: 'showcase',
  stage_label: 'Showcase',
  ...over,
});
const scheduleOf = matches =>
  clubDaySchedule(clubDayRows(matches, IFA.id), IFA, '2026-12-06');

describe('IgClubDayFixtures helpers', () => {
  it('splits a kickoff into clock and AM/PM', () => {
    expect(splitClock('10:00AM')).toEqual({ main: '10:00', suffix: 'AM' });
    expect(splitClock('3:30 pm')).toEqual({ main: '3:30', suffix: 'PM' });
    expect(splitClock(null)).toEqual({ main: 'TBD', suffix: '' });
  });

  it('is FIXTURES until every match is in, then RESULTS', () => {
    expect(fixturesTitle('preview')).toBe('FIXTURES');
    expect(fixturesTitle('progress')).toBe('FIXTURES');
    expect(fixturesTitle('recap')).toBe('RESULTS');
  });
});

describe('IgClubDayFixtures', () => {
  it('a day not yet started: FIXTURES, kickoffs, no 0-0', () => {
    const w = mount(IgClubDayFixtures, {
      props: { schedule: scheduleOf([match(), match()]) },
    });
    expect(w.find('[data-testid="fx-title"]').text()).toBe('FIXTURES');
    expect(w.find('[data-testid="fx-kicker"]').text()).toBe('2 matches');
    expect(w.findAll('[data-testid="fx-row"]')).toHaveLength(2);
    for (const when of w.findAll('[data-testid="fx-when"]')) {
      expect(when.text()).not.toMatch(/\d-\d/);
    }
  });

  it('mid-day: the record so far, scores on finals, NEXT on the next', () => {
    const w = mount(IgClubDayFixtures, {
      props: {
        schedule: scheduleOf([
          match({ match_status: 'completed', home_score: 2, away_score: 1 }),
          match(),
        ]),
      },
    });
    expect(w.find('[data-testid="fx-title"]').text()).toBe('FIXTURES');
    expect(w.find('[data-testid="fx-kicker"]').text()).toBe(
      '1 of 2 played · W1 D0 L0'
    );
    const [first, second] = w.findAll('[data-testid="fx-row"]');
    expect(first.find('[data-testid="fx-when"]').text()).toContain('WIN');
    expect(second.classes()).toContain('row--next');
  });

  it('every match in: RESULTS', () => {
    const w = mount(IgClubDayFixtures, {
      props: {
        schedule: scheduleOf([
          match({ match_status: 'completed', home_score: 0, away_score: 0 }),
        ]),
      },
    });
    expect(w.find('[data-testid="fx-title"]').text()).toBe('RESULTS');
    expect(w.find('[data-testid="fx-when"]').text()).toContain('DRAW');
  });
});

describe('IgClubDayModal design picker', () => {
  it('offers both designs and swaps the preview', async () => {
    const w = mount(IgClubDayModal, {
      props: { open: true, schedule: scheduleOf([match()]) },
    });
    const preview = () =>
      w.find(
        '[data-testid="card-preview"] [data-testid="club-day-preview-card"]'
      );
    expect(preview().attributes('data-template')).toBe('fest-schedule');
    await w.find('[data-testid="club-day-design-fixtures"]').trigger('click');
    expect(preview().attributes('data-template')).toBe('club-day-fixtures');
    expect(
      w
        .find('[data-testid="club-day-design-fixtures"]')
        .attributes('aria-pressed')
    ).toBe('true');
  });
});
