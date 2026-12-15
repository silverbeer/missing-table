/**
 * The router (SB-2167, SB-2168): a route per tab, old links still work, and
 * the app mounts only after the first navigation.
 */
import { describe, it, expect, vi } from 'vitest';
import { createApp, h } from 'vue';
import { createMemoryHistory } from 'vue-router';
import {
  createAppRouter,
  mountWhenReady,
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

  it('keeps a push or invite link exactly as given', async () => {
    const route = await at('/?matchId=501&code=INVITE');
    expect(route.meta.tab).toBe('table');
    expect(route.fullPath).toBe('/?matchId=501&code=INVITE');
  });

  it('an unknown tab id goes home', () => {
    expect(tabPath('nope')).toBe('/');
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
