/**
 * SB-2167: the router is installed without changing what any address does.
 */
import { describe, it, expect, vi } from 'vitest';
import { createApp, h } from 'vue';
import { createMemoryHistory } from 'vue-router';
import { createAppRouter, mountWhenReady, routes } from '@/router';

describe('createAppRouter', () => {
  it('has one catch-all route, so every address still reaches App', () => {
    expect(routes).toHaveLength(1);
  });

  it.each([
    '/',
    '/rating?age=U15&league=Homegrown',
    '/ranking',
    '/tournaments/12?day=2026-12-02&team=5',
    '/privacy',
    '/oauth/consent?authorization_id=abc',
    '/?matchId=501&code=INVITE',
    '/anything/else',
  ])('keeps %s exactly as given', async path => {
    const router = createAppRouter(createMemoryHistory());
    await router.push(path);
    expect(router.currentRoute.value.name).toBe('app');
    expect(router.currentRoute.value.fullPath).toBe(path);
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
    // App's setup saw the finished navigation, not the start location: any
    // address App rewrites while mounting can no longer be overwritten.
    expect(seen).toEqual(['/rating?age=U15']);
    app.unmount();
  });
});
