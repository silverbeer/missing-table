/**
 * How the Power Rating works (SB-1811).
 *
 * What these guard: the screen opens from the panel header and closes from
 * ✕, the backdrop and Escape; the safeguarding line about the margin cap is
 * there; the worked example's +13 and −21 are what the formula gives, not
 * typed-in numbers; and the copy says matches, never games, and never
 * presents itself as an official MLS NEXT ranking.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import {
  HOME_EDGE,
  K,
  expectedScore,
  marginFactor,
  ratingChange,
} from '@/utils/powerRatingModel';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    apiRequest,
    isAuthenticated: { value: false },
    state: {},
  }),
}));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));

import PowerRatingHowItWorks from '@/components/ranking/PowerRatingHowItWorks.vue';
import PowerRatingPanel from '@/components/ranking/PowerRatingPanel.vue';

const RANKINGS = {
  league: 'Homegrown',
  age_group: 'U17',
  season: '2026-2027',
  view: 'conference',
  conferences: ['Northeast'],
  run: { id: 1, computed_at: '2026-12-15T10:00:04Z' },
  movement_since: null,
  publication: { national: false, reason: 'not connected' },
  coverage: { teams_in_pool: 147, min_matches: 6, note: 'MT Power Rating' },
  tiers: [],
  teams: [
    {
      rank: null,
      team_id: 21,
      team: 'IFA U17',
      rating: 1600,
      mp: 10,
      w: 6,
      d: 2,
      l: 2,
      conference: 'Northeast',
      conference_rank: 1,
      badges: [],
    },
  ],
  unranked: [],
};

const stubs = { global: { stubs: { Teleport: true } } };
const mountScreen = (props = {}) =>
  mount(PowerRatingHowItWorks, { props, ...stubs });

describe('Power Rating model (SB-1811)', () => {
  it('gives the worked example from the formula: +13 for 2–0, −21 for 0–1', () => {
    const e = expectedScore(1600, 1500, HOME_EDGE);
    expect(e).toBeCloseTo(0.7034, 3);
    const win = ratingChange({
      rating: 1600,
      opponent: 1500,
      home: HOME_EDGE,
      goalsFor: 2,
      goalsAgainst: 0,
    });
    const loss = ratingChange({
      rating: 1600,
      opponent: 1500,
      home: HOME_EDGE,
      goalsFor: 0,
      goalsAgainst: 1,
    });
    expect(win).toBeCloseTo(K * 1.5 * (1 - e), 10);
    expect(Math.round(win)).toBe(13);
    expect(Math.round(loss)).toBe(-21);
  });

  it('caps the margin factor at 3 goals', () => {
    expect(marginFactor(0)).toBe(1);
    expect(marginFactor(1)).toBe(1);
    expect(marginFactor(-2)).toBe(1.5);
    expect(marginFactor(3)).toBe(1.75);
    expect(marginFactor(7)).toBe(1.75);
  });

  it('is equal and opposite at equal K, and a draw between equals moves nothing', () => {
    const a = ratingChange({
      rating: 1550,
      opponent: 1480,
      goalsFor: 1,
      goalsAgainst: 1,
    });
    const b = ratingChange({
      rating: 1480,
      opponent: 1550,
      goalsFor: 1,
      goalsAgainst: 1,
    });
    expect(a + b).toBeCloseTo(0, 10);
    expect(
      ratingChange({
        rating: 1500,
        opponent: 1500,
        goalsFor: 2,
        goalsAgainst: 2,
      })
    ).toBe(0);
  });
});

describe('PowerRatingHowItWorks (SB-1811)', () => {
  afterEach(() => {
    document.body.innerHTML = '';
  });

  it('shows the worked example computed from the formula', () => {
    const w = mountScreen();
    const text = w.get('[data-testid="pr-how-example"]').text();
    expect(text).toContain('A 1,600 team plays a 1,500 team at home');
    expect(text).toContain('70% of the points');
    expect(w.get('[data-testid="pr-how-example-win"]').text()).toMatch(
      /wins 2–0:\s*\+13/
    );
    expect(w.get('[data-testid="pr-how-example-loss"]').text()).toMatch(
      /loses 0–1:\s*−21/
    );
  });

  it('shows an upset at a neutral venue, computed from the formula', () => {
    // 1,500 beats 1,700 at a tournament: E = 0.24, 30 × 1 × 0.76 = +23.
    const text = mountScreen()
      .get('[data-testid="pr-how-example-upset"]')
      .text();
    expect(text).toContain('a 1,500 team beats a 1,700 team 1–0');
    expect(text).toContain('only 24% of the points');
    expect(text).toMatch(/worth\s*\+23/);
  });

  it('shows what a rating gap means, from the formula', () => {
    const rows = mountScreen()
      .get('[data-testid="pr-how-expect"]')
      .findAll('tbody tr')
      .map(r => r.text());
    expect(rows).toEqual([
      expect.stringMatching(/None\s*50% of the points/),
      expect.stringMatching(/50 points\s*57% of the points/),
      expect.stringMatching(/100 points\s*64% of the points/),
      expect.stringMatching(/200 points\s*76% of the points/),
      expect.stringMatching(/300 points\s*85% of the points/),
    ]);
  });

  it('keeps the maths behind a disclosure', () => {
    const maths = mountScreen().get('[data-testid="pr-how-maths"]');
    expect(maths.element.tagName).toBe('DETAILS');
    expect(maths.get('summary').text()).toBe('The maths');
  });

  it('explains when it is updated', () => {
    const text = mountScreen().get('[data-testid="pr-how-cadence"]').text();
    expect(text).toMatch(/Every night, at 10:00 UTC \(.+\)/);
    expect(text).toContain('replays the whole season from its first match');
    expect(text).toContain('A corrected score or a late result');
    expect(text).toContain('nothing changes and no new list is made');
    expect(text).toContain('Updated, at the top of the list');
  });

  it('states the formula, K and G', () => {
    const w = mountScreen();
    const formula = w.get('[data-testid="pr-how-formula"]').text();
    expect(formula).toContain('E = 1 / (1 + 10^(−(R_team − R_opp + H)/400))');
    expect(formula).toContain('new R = R + K × G × (S − E)');
    const table = w.get('[data-testid="pr-how-table"]').text();
    expect(table).toContain('30 in every competition');
    expect(table).toContain("60 for a team's first 8 rated matches");
    expect(table).toMatch(/1\.5 for 2 goals.*1\.75 for\s+3 goals or more/s);
  });

  it('carries the safeguarding line', () => {
    expect(
      mountScreen().get('[data-testid="pr-how-safeguard"]').text()
    ).toContain('Winning by more than 3 goals earns nothing extra.');
  });

  it('covers what counts, badges, tiers, the national rule and cadence', () => {
    const text = mountScreen().text();
    expect(text).toContain('counts as a draw');
    expect(text).toContain('Forfeits are not rated');
    expect(text).toContain('start with the 2026 fall segment');
    expect(text).toContain('No result from last season (2025-26) is used');
    expect(text).not.toMatch(/Copa|showcase/i);
    expect(text).toContain('Provisional');
    expect(text).toContain('Low cross-conference data');
    expect(
      mountScreen().get('[data-testid="pr-how-pro-academy"]').text()
    ).toMatch(
      /They are not in the Homegrown list\. At U16, U17 and U19 they\s+have a list of their own, on the same rating scale/
    );
    expect(text).toMatch(/Elite\s+1,700\+/);
    expect(text).toMatch(/Contender\s+1,600\+/);
    expect(text).toMatch(/Above average\s+1,500\+/);
    expect(text).toContain('at least 90% of the teams');
    expect(text).toContain('at least 5 matches against other');
    expect(text).toContain('MLS NEXT Fest');
    expect(text).toContain('Arrows');
    expect(text).toContain('a week earlier');
    expect(text).toContain('Strength of schedule');
  });

  it('names its source as MT and its whole scope, not one age group (SB-2152)', () => {
    expect(mountScreen().get('[data-testid="pr-how-source"]').text()).toBe(
      'MT Power Rating: Homegrown teams U15 to U19 and pro academies U16 to U19, from results in MT.'
    );
    expect(mountScreen().get('[data-testid="pr-how-summary"]').text()).toMatch(
      /pro academy\s+squad from U16 to U19/
    );
  });

  it('says matches, never games, and claims no official ranking', () => {
    const text = mountScreen().text();
    expect(text).not.toMatch(/\bgames?\b/i);
    expect(text).not.toMatch(/official/i);
    expect(text).not.toMatch(/MLS NEXT rank/i);
  });

  it('closes from the ✕, the backdrop and Escape', async () => {
    const w = mountScreen();
    await w.get('[data-testid="pr-how-close"]').trigger('click');
    await w.get('[data-testid="pr-how-overlay"]').trigger('click');
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    expect(w.emitted('close')).toHaveLength(3);
    w.unmount();
  });

  it('a click inside the card does not close it', async () => {
    const w = mountScreen();
    await w.get('[data-testid="pr-how-table"]').trigger('click');
    expect(w.emitted('close')).toBeUndefined();
    w.unmount();
  });

  it('stops listening for Escape once closed', () => {
    const w = mountScreen();
    w.unmount();
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    expect(w.emitted('close')).toBeUndefined();
  });
});

describe('PowerRatingPanel → How it works (SB-1811)', () => {
  beforeEach(() => {
    apiRequest.mockReset();
    apiRequest.mockImplementation(url =>
      Promise.resolve(url.includes('/api/rankings') ? RANKINGS : [])
    );
  });

  it('opens from the header link and closes again', async () => {
    const w = mount(PowerRatingPanel, { ...stubs, attachTo: document.body });
    await flushPromises();
    expect(w.find('[data-testid="pr-how-overlay"]').exists()).toBe(false);

    await w.get('[data-testid="pr-how-link"]').trigger('click');
    expect(w.find('[data-testid="pr-how-overlay"]').exists()).toBe(true);
    expect(w.get('[data-testid="pr-how-source"]').text()).toContain(
      'U15 to U19'
    );

    await w.get('[data-testid="pr-how-close"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="pr-how-overlay"]').exists()).toBe(false);
    expect(document.activeElement).toBe(
      w.get('[data-testid="pr-how-link"]').element
    );

    await w.get('[data-testid="pr-how-link"]').trigger('click');
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await flushPromises();
    expect(w.find('[data-testid="pr-how-overlay"]').exists()).toBe(false);
    w.unmount();
  });
});

describe('PowerRatingHowItWorks: season and tournaments (SB-2142)', () => {
  afterEach(() => {
    document.body.innerHTML = '';
  });
  const screen = () =>
    mount(PowerRatingHowItWorks, { global: { stubs: { Teleport: true } } });

  it('names the rated tournaments', () => {
    const text = screen().get('[data-testid="pr-how-tournaments"]').text();
    expect(text).toMatch(/MLS NEXT Fest\s+\(December 2026\)/);
    expect(text).toContain('Generation adidas Cup');
    expect(text).toMatch(/spring\s+MLS NEXT Flex\s+event/);
    expect(text).toContain('MLS NEXT Cup');
    expect(text).toContain('Other tournaments are not rated');
  });

  it('says next season starts from this one, following the squad', () => {
    const text = screen().get('[data-testid="pr-how-next-season"]').text();
    expect(text).toContain('2027-28, starts from where 2026-27 ends');
    expect(text).toContain("this season's U15 rating starts next season's U16");
    // 30% carry (ROLLOVER_CARRY, SB-2188): 1500 + 0.3 × 300.
    expect(text).toMatch(/keeps\s+30% of its distance/);
    expect(text).toMatch(/1,800 team starts next season at\s+1,590/);
    expect(text).toMatch(/1,400 team at\s+1,470/);
    expect(text).toMatch(/U15 teams start at\s+1,500/);
    expect(text).toContain("U15 list appears once that season's MLS NEXT Fest");
  });
});

describe('PowerRatingHowItWorks: pro academies and the first 8 (SB-2144)', () => {
  afterEach(() => {
    document.body.innerHTML = '';
  });
  const screen = () =>
    mount(PowerRatingHowItWorks, { global: { stubs: { Teleport: true } } });

  it('says pro academy squads start higher, by age group', () => {
    const text = screen().get('[data-testid="pr-how-pro-start"]').text();
    expect(text).toContain('pro academy squads start higher');
    expect(text).toMatch(/1,550\s+at U16/);
    expect(text).toMatch(/1,625\s+at U17/);
    expect(text).toMatch(/1,700\s+at U19/);
  });

  it('explains playing up and the Fest U15 squad', () => {
    const text = screen().get('[data-testid="pr-how-pro-academy"]').text();
    expect(text).toContain('one age group up');
    expect(text).toContain('Pro Player Pathway League');
    expect(text).toContain('count in its U16 rating');
  });

  it('answers where bridge and Fest matches are rated (SB-2188)', () => {
    const w = screen();
    expect(w.get('[data-testid="pr-how-pro-bridge"]').text()).toContain(
      'has that match rated at U16'
    );
    expect(w.get('[data-testid="pr-how-pro-fest"]').text()).toContain(
      'Homegrown U15 team and a pro academy is not rated'
    );
  });

  it('says pro starts are fixed for the season', () => {
    expect(screen().get('[data-testid="pr-how-pro-start"]').text()).toContain(
      'fixed for the season'
    );
  });

  it('says only Homegrown teams start at 1,500', () => {
    const text = screen().get('[data-testid="pr-how-summary"]').text();
    expect(text).toMatch(/Every\s+Homegrown team starts at\s+1,500/);
  });

  it('applies the goal margin to the loser too', () => {
    expect(screen().get('[data-testid="pr-how-margin"]').text()).toContain(
      'costs 1.5 or 1.75 times as much'
    );
  });

  it('defines strength of schedule precisely', () => {
    const text = screen().get('[data-testid="pr-how-badges"]').text();
    expect(text).toContain('each as it stood before that match');
    expect(text).toContain('An opponent played twice counts twice');
  });

  it('explains why the first 8 matches count double', () => {
    expect(screen().text()).toContain('it gets there by mid-season');
  });
});
