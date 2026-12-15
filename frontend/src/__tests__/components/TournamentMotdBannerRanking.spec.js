/**
 * TournamentMotdBanner — the cross-conference leaders link (SB-1933).
 *
 * Points at the Ranking tab's leaderboards for the pick's age group, in the
 * teams' league when the match carries one, else Homegrown.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import TournamentMotdBanner from '@/components/TournamentMotdBanner.vue';

const pick = (matchOver = {}) => ({
  match_date: '2026-12-02',
  blurb: null,
  reasons: null,
  match: {
    id: 501,
    tournament_name: '2026 MLS NEXT Fest',
    home_team: { id: 1, name: 'IFA' },
    away_team: { id: 2, name: 'AC River' },
    age_group: { id: 5, name: 'U17' },
    home_score: null,
    away_score: null,
    ...matchOver,
  },
});

// Closed by default (SB-1935): the link lives in the opened banner.
const mountOpen = async props => {
  const w = mount(TournamentMotdBanner, { props });
  await w.find('[data-testid="motd-disclosure"]').trigger('click');
  return w;
};

const link = async props =>
  (await mountOpen(props)).find('[data-testid="motd-ranking-link"]');

describe('TournamentMotdBanner ranking link', () => {
  it('links to the age group on the Ranking tab, Homegrown by default', async () => {
    const a = await link({ pick: pick() });
    expect(a.exists()).toBe(true);
    expect(a.element.tagName).toBe('A');
    expect(a.text()).toBe('See the cross-conference leaders →');
    expect(a.attributes('href')).toBe('/rating?age=U17&league=Homegrown');
  });

  it("uses the teams' league when the match carries one", async () => {
    const a = await link({
      pick: pick({
        home_team_league_name: 'Academy',
        away_team_league_name: 'Academy',
      }),
    });
    expect(a.attributes('href')).toBe('/rating?age=U17&league=Academy');
  });

  it('falls back to Homegrown when the two teams are in different leagues', async () => {
    const a = await link({
      pick: pick({
        home_team_league_name: 'Academy',
        away_team_league_name: 'Homegrown',
      }),
    });
    expect(a.attributes('href')).toBe('/rating?age=U17&league=Homegrown');
  });

  it('reads the age group name off a flat match too', async () => {
    const a = await link({
      pick: pick({ age_group: undefined, age_group_name: 'U15' }),
    });
    expect(a.attributes('href')).toBe('/rating?age=U15&league=Homegrown');
  });

  it('is shown to signed-out visitors as well, beside the share when signed in', async () => {
    expect((await link({ pick: pick() })).exists()).toBe(true);
    const w = await mountOpen({ pick: pick(), canShare: true });
    expect(w.find('[data-testid="motd-ranking-link"]').exists()).toBe(true);
    expect(w.find('[data-testid="motd-share"]').exists()).toBe(true);
  });

  it('is left out when the pick has no age group', async () => {
    const a = await link({ pick: pick({ age_group: null }) });
    expect(a.exists()).toBe(false);
  });
});

// A router link (SB-2173): a plain click stays in the app, a modified click
// is the browser's (new tab), and without a router the href does its job.
describe('TournamentMotdBanner ranking link in the app (SB-2173)', () => {
  const inApp = async () => {
    const { createMemoryHistory } = await import('vue-router');
    const { createAppRouter } = await import('@/router');
    const router = createAppRouter(createMemoryHistory());
    await router.push('/tournaments/9');
    const w = mount(TournamentMotdBanner, {
      props: { pick: pick() },
      global: { plugins: [router] },
    });
    await w.find('[data-testid="motd-disclosure"]').trigger('click');
    return { router, a: w.find('[data-testid="motd-ranking-link"]') };
  };

  it('a click opens the Rating tab without reloading the page', async () => {
    const { router, a } = await inApp();
    const event = new MouseEvent('click', { bubbles: true, cancelable: true });
    a.element.dispatchEvent(event);
    await new Promise(r => setTimeout(r));
    expect(event.defaultPrevented).toBe(true);
    expect(router.currentRoute.value.fullPath).toBe(
      '/rating?age=U17&league=Homegrown'
    );
  });

  it('a cmd-click is left to the browser', async () => {
    const { router, a } = await inApp();
    const event = new MouseEvent('click', {
      bubbles: true,
      cancelable: true,
      metaKey: true,
    });
    a.element.dispatchEvent(event);
    await new Promise(r => setTimeout(r));
    expect(event.defaultPrevented).toBe(false);
    expect(router.currentRoute.value.fullPath).toBe('/tournaments/9');
  });
});
