/**
 * The router (SB-2167, SB-2168): a route per tab, old links still work, and
 * the app mounts only after the first navigation.
 */
import { myClubLocation, readMyClubRoute } from '@/utils/filterQuery';
import { afterEach, beforeEach, describe, it, expect, vi } from 'vitest';
import { createApp, h } from 'vue';
import { createMemoryHistory } from 'vue-router';
import {
  createAppRouter,
  mountWhenReady,
  openMatch,
  scrollBehavior,
  tabPath,
  TAB_PATHS,
} from '@/router';

const at = async path => {
  const router = createAppRouter(createMemoryHistory());
  await router.push(path);
  return router.currentRoute.value;
};

describe('a route per tab (SB-2168)', () => {
  it.each(Object.entries(TAB_PATHS))('%s lives at %s', async (tab, path) => {
    const route = await at(path);
    expect(route.meta.tab).toBe(tab);
    expect(tabPath(tab)).toBe(path);
  });

  it('a tournament id is part of the Tournaments route', async () => {
    const route = await at('/tournaments/12?day=2026-12-02&team=5');
    expect(route.meta.tab).toBe('match-center');
    expect(route.params.id).toBe('12');
    expect(route.fullPath).toBe('/tournaments/12?day=2026-12-02&team=5');
  });

  it('an old /ranking link lands on /rating, query kept (SB-2152)', async () => {
    const route = await at('/ranking?age=U15&league=Homegrown');
    expect(route.fullPath).toBe('/rating?age=U15&league=Homegrown');
    expect(route.meta.tab).toBe('ranking');
  });

  it.each([
    ['/privacy', 'privacy'],
    ['/oauth/consent?authorization_id=abc', 'oauth-consent'],
  ])('%s is its own page, outside the tabs', async (path, name) => {
    const route = await at(path);
    expect(route.name).toBe(name);
    expect(route.meta.tab).toBeNull();
    expect(route.fullPath).toBe(path);
  });

  it.each(['/auth/callback#access_token=x', '/anything/else'])(
    'an unknown address shows the Table and keeps itself: %s',
    async path => {
      const route = await at(path);
      expect(route.meta.tab).toBe('table');
      expect(route.fullPath).toBe(path);
    }
  );

  it('keeps an invite link exactly as given', async () => {
    const route = await at('/?code=INVITE');
    expect(route.meta.tab).toBe('table');
    expect(route.fullPath).toBe('/?code=INVITE');
  });

  it('an unknown tab id goes home', () => {
    expect(tabPath('nope')).toBe('/');
  });
});

describe('match details (SB-2171)', () => {
  it('/matches/<id> is the match page, needing a login', async () => {
    const route = await at('/matches/501');
    expect(route.name).toBe('match');
    expect(route.params.id).toBe('501');
    expect(route.meta.requiresAuth).toBe(true);
  });

  it('a non-numeric id is not a match', async () => {
    const route = await at('/matches/abc');
    expect(route.name).toBe('not-found');
  });

  it.each([
    ['/?matchId=501', '/matches/501'],
    ['/?matchId=501&code=INVITE', '/matches/501?code=INVITE'],
    ['/fixtures?matchId=7', '/matches/7'],
  ])('an old link %s goes to %s', async (from, to) => {
    expect((await at(from)).fullPath).toBe(to);
  });

  it('a ?matchId that is not a number is left alone', async () => {
    expect((await at('/?matchId=x')).fullPath).toBe('/?matchId=x');
  });

  it('openMatch puts what the opener knows in the history entry', async () => {
    const router = createAppRouter(createMemoryHistory());
    await router.push('/fixtures');
    await openMatch(router, 78, {
      share: true,
      motw: { blurb: 'Pathway line.', reasons: ['x'], pick_number: 4, id: 9 },
      backLabel: 'Back to tournament',
    });
    expect(router.currentRoute.value.fullPath).toBe('/matches/78');
    // (A browser's history also records `back`; memory history does not.)
    expect(router.options.history.state).toMatchObject({
      mtShare: true,
      mtMotw: { blurb: 'Pathway line.', reasons: ['x'], pick_number: 4 },
      mtBackLabel: 'Back to tournament',
    });
  });
});

describe('deep links inside tabs (SB-2173)', () => {
  it('/rating/power is the Rating tab on its Power Rating', async () => {
    const route = await at('/rating/power?age=U17&team=42');
    expect(route.name).toBe('ranking');
    expect(route.meta.tab).toBe('ranking');
    expect(route.params.view).toBe('power');
    expect((await at('/rating')).params.view).toBeFalsy();
  });

  it('no other Rating view exists', async () => {
    expect((await at('/rating/other')).name).toBe('not-found');
  });

  it('/admin/<section> is the Admin tab', async () => {
    const route = await at('/admin/teams');
    expect(route.meta.tab).toBe('admin');
    expect(route.params.section).toBe('teams');
  });

  it('/my-club/pitch is the squad on a pitch (SB-2223)', async () => {
    const route = await at('/my-club/pitch?team=19&age=3');
    expect(route.meta.tab).toBe('my-club');
    const shown = readMyClubRoute(route);
    expect(shown).toEqual({ view: 'pitch', teamId: 19, ageGroupId: 3 });
    expect(myClubLocation(shown).path).toBe('/my-club/pitch');
  });

  it('/my-club/golden-boot is a view of the My Club tab', async () => {
    const route = await at('/my-club/golden-boot?team=19&age=3');
    expect(route.name).toBe('my-club');
    expect(readMyClubRoute(route)).toEqual({
      view: 'golden-boot',
      teamId: 19,
      ageGroupId: 3,
    });
    expect(readMyClubRoute(await at('/my-club?team=x&age='))).toEqual({
      view: 'squad',
      teamId: null,
      ageGroupId: null,
    });
    expect((await at('/my-club/other')).name).toBe('not-found');
    expect(myClubLocation({ view: 'golden-boot', teamId: 19 })).toEqual({
      path: '/my-club/golden-boot',
      query: { team: '19' },
    });
  });

  it('/my-club/players/<id> is a player on the My Club tab', async () => {
    const route = await at(
      '/my-club/players/5b1c6a2e-0d3f-4c8e-9a71-2f4e6b8d0c13'
    );
    expect(route.name).toBe('my-club-player');
    expect(route.meta).toMatchObject({ tab: 'my-club', requiresAuth: true });
    expect(route.params.playerId).toBe('5b1c6a2e-0d3f-4c8e-9a71-2f4e6b8d0c13');
    expect((await at('/my-club/players/abc')).name).toBe('not-found');
    expect((await at('/my-club/players/7')).name).toBe('not-found');
  });

  it('/live/<match id> is a match on the LIVE tab', async () => {
    const route = await at('/live/12');
    expect(route.meta.tab).toBe('live');
    expect(route.params.matchId).toBe('12');
    expect((await at('/live/abc')).name).toBe('not-found');
  });
});

describe('scrollBehavior', () => {
  it('leaves the scroll alone on a new navigation', async () => {
    expect(await scrollBehavior({}, {}, null)).toBe(false);
  });

  it('restores the saved position on Back / Forward', async () => {
    expect(await scrollBehavior({}, {}, { left: 0, top: 0 })).toEqual({
      left: 0,
      top: 0,
    });
  });
  describe('through a refetch (SB-2172)', () => {
    let height;
    let scrollY;
    const frame = () => new Promise(r => setTimeout(r, 20));

    beforeEach(() => {
      height = 2000;
      scrollY = 0;
      vi.spyOn(
        document.documentElement,
        'scrollHeight',
        'get'
      ).mockImplementation(() => height);
      vi.spyOn(window, 'innerHeight', 'get').mockReturnValue(800);
      vi.spyOn(window, 'scrollY', 'get').mockImplementation(() => scrollY);
      vi.spyOn(window, 'scrollTo').mockImplementation((x, y) => {
        // A short page clamps, as a browser does.
        scrollY = Math.min(y, Math.max(0, height - 800));
      });
      vi.spyOn(window, 'requestAnimationFrame').mockImplementation(cb =>
        setTimeout(cb, 5)
      );
    });

    afterEach(() => vi.restoreAllMocks());

    it('puts the position back when the page collapses and grows again', async () => {
      await scrollBehavior({}, {}, { left: 0, top: 300 });
      window.scrollTo(0, 300);
      // The tab shows its loading state: the browser clamps to 0.
      height = 800;
      window.scrollTo(0, 300);
      expect(scrollY).toBe(0);
      await frame();
      height = 2000;
      await frame();
      expect(scrollY).toBe(300);
    });

    it('lets go once the viewer scrolls themselves', async () => {
      await scrollBehavior({}, {}, { left: 0, top: 300 });
      window.dispatchEvent(new Event('wheel'));
      scrollY = 0;
      await frame();
      expect(scrollY).toBe(0);
    });
  });
});

describe('mountWhenReady', () => {
  it('mounts only after the first navigation has finished', async () => {
    // The page loads at this address, as a browser would: the router's own
    // first navigation (started by app.use) is what has to finish.
    const history = createMemoryHistory();
    history.replace('/rating?age=U15');
    const router = createAppRouter(history);
    const seen = [];
    const app = createApp({
      setup() {
        seen.push(router.currentRoute.value.fullPath);
        return () => h('div');
      },
    });
    const ready = vi.spyOn(router, 'isReady');

    await mountWhenReady(app, router, document.createElement('div'));

    expect(ready).toHaveBeenCalled();
    expect(seen).toEqual(['/rating?age=U15']);
    app.unmount();
  });
});
