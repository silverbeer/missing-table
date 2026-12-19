/**
 * The web app's router (epic "MT — Web Navigation").
 *
 * SB-2167 installed it; SB-2168 gives every tab a route. App.vue still draws
 * every screen: a route's `meta.tab` says which tab is open, and App's
 * `currentTab` reads it (and pushes a route when assigned). Later slices move
 * the remaining deep links (match, team fixtures, filters) onto the router.
 */
import { createRouter } from 'vue-router';

/** Renders nothing: App.vue draws the screen for `meta.tab`. */
const AppShell = { name: 'AppShell', render: () => null };

/** Each tab's address. The ids are App.vue's tab ids (kept for analytics). */
export const TAB_PATHS = {
  table: '/',
  scores: '/fixtures',
  'match-center': '/tournaments',
  ranking: '/rating',
  'add-match': '/add-fixture',
  'my-club': '/my-club',
  admin: '/admin',
  chat: '/chat',
  profile: '/profile',
  live: '/live',
};

export const tabPath = tab => TAB_PATHS[tab] || '/';

// Every tab but the Table needs a login (MT is invite-only, SB-1768). A
// signed-out visitor to one sees the landing page and the login prompt, and
// returns to the same address after signing in (SB-2169).
const tabRoute = (tab, path = TAB_PATHS[tab]) => ({
  path,
  name: tab,
  component: AppShell,
  meta: { tab, requiresAuth: tab !== 'table' },
});

export const routes = [
  tabRoute('table'),
  tabRoute('scores'),
  // /tournaments is the index, /tournaments/<id> one tournament (SB-1767).
  // TournamentMatchCenter still reads the id itself until SB-2170.
  tabRoute('match-center', '/tournaments/:id?'),
  // /rating is the Leaderboards, /rating/power the Power Rating (SB-2173).
  tabRoute('ranking', '/rating/:view(power)?'),
  // Old /ranking links (Fest MOTD cards, Instagram) keep working (SB-2152).
  {
    path: '/ranking',
    redirect: to => ({ path: '/rating', query: to.query, hash: to.hash }),
  },
  tabRoute('add-match'),
  // /my-club is the squad, /my-club/pitch the squad on a pitch (SB-2223),
  // /my-club/golden-boot the Golden Boot (SB-2222).
  tabRoute('my-club', '/my-club/:view(golden-boot|pitch)?'),
  // One player's page on the My Club tab (SB-2173), by the player's user
  // id (a UUID). Its own name, so the My Club tab button goes back to the
  // roster.
  {
    ...tabRoute('my-club', '/my-club/players/:playerId([0-9a-fA-F-]{36})'),
    name: 'my-club-player',
  },
  // /admin/<section> (SB-2173); AdminPanel falls back to the first section
  // the role can see.
  tabRoute('admin', '/admin/:section?'),
  tabRoute('chat'),
  tabRoute('profile'),
  // /live/<match id> (SB-2173); /live alone is the picker.
  tabRoute('live', '/live/:matchId(\\d+)?'),
  // One match's details (SB-2171), drawn over the tab it was opened from
  // (App.vue keeps that tab underneath), so Back closes it and the link can
  // be shared.
  {
    path: '/matches/:id(\\d+)',
    name: 'match',
    component: AppShell,
    meta: { tab: null, requiresAuth: true },
  },
  // Pages outside the tabs, drawn by App.vue from the path (full loads only).
  {
    path: '/privacy',
    name: 'privacy',
    component: AppShell,
    meta: { tab: null },
  },
  {
    path: '/oauth/consent',
    name: 'oauth-consent',
    component: AppShell,
    meta: { tab: null, requiresAuth: true },
  },
  // Anything else (e.g. Google's /auth/callback with its #access_token) shows
  // the Table and keeps its address, as it did before the router.
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: AppShell,
    meta: { tab: 'table' },
  },
];

/** The page is short until the tab refetches: retry each frame for up to 2s. */
const waitUntilReachable = (top, until = Date.now() + 2000) =>
  new Promise(resolve => {
    const attempt = () => {
      const reachable =
        document.documentElement.scrollHeight - window.innerHeight >= top;
      if (reachable || Date.now() > until) resolve();
      else requestAnimationFrame(attempt);
    };
    attempt();
  });

/**
 * Back / Forward return to where the page was scrolled (SB-2154's behaviour,
 * now for every tab). A new navigation leaves the scroll where it is, as a
 * tab click always has.
 */
export async function scrollBehavior(to, from, savedPosition) {
  if (!savedPosition) return false;
  const top = savedPosition.top || 0;
  await waitUntilReachable(top);
  holdScroll(top);
  return savedPosition;
}

/**
 * A tab can paint, collapse to a loading state while it refetches, and paint
 * again: the browser clamps the restored position to the short page and it
 * is lost. For up to 2s, put it back whenever the page is tall enough again,
 * unless the viewer has scrolled or pressed a key themselves.
 */
const holdScroll = (top, until = Date.now() + 2000) => {
  if (!top || typeof window === 'undefined') return;
  let held = true;
  const release = () => {
    held = false;
  };
  const inputs = ['wheel', 'touchstart', 'keydown', 'mousedown'];
  inputs.forEach(e =>
    window.addEventListener(e, release, { once: true, passive: true })
  );
  const check = () => {
    if (!held || Date.now() > until) {
      inputs.forEach(e => window.removeEventListener(e, release));
      return;
    }
    const reachable =
      document.documentElement.scrollHeight - window.innerHeight >= top;
    if (reachable && window.scrollY < top) window.scrollTo(0, top);
    requestAnimationFrame(check);
  };
  requestAnimationFrame(check);
};

/**
 * `?matchId=N` on any address is the old match link (push notifications,
 * Slack, Instagram, SB-86): it goes to `/matches/N` for good. Anything else
 * in the query (an invite `?code=`) comes along.
 */
export function matchIdRedirect(to) {
  const id = to.query.matchId;
  if (typeof id !== 'string' || !/^\d+$/.test(id)) return undefined;
  const query = { ...to.query };
  delete query.matchId;
  return { path: `/matches/${id}`, query, hash: to.hash, replace: true };
}

/**
 * Open a match's details. `share` opens the share sheet on arrival; `motw`
 * (`{ blurb, reasons, pick_number }`) marks it Match of the Week; `backLabel`
 * names where Back goes. They ride in the history entry's state, so a reload
 * keeps them and a shared link (which has none) shows the plain page.
 */
export function openMatch(
  router,
  id,
  { share = false, motw = null, backLabel = null } = {}
) {
  return router.push({
    path: `/matches/${id}`,
    state: {
      mtShare: share,
      mtMotw: motw
        ? {
            blurb: motw.blurb ?? null,
            reasons: motw.reasons ?? null,
            pick_number: motw.pick_number ?? null,
          }
        : null,
      mtBackLabel: backLabel,
    },
  });
}

/** A router over `history` (`createWebHistory()` in the app, memory in tests). */
export function createAppRouter(history) {
  const router = createRouter({ history, routes, scrollBehavior });
  router.beforeEach(matchIdRedirect);
  return router;
}

/**
 * Mount `app` only after the router's first navigation has finished.
 *
 * The first navigation ends by writing the address the page loaded with back
 * into the browser. App.vue rewrites the address while it mounts (it strips
 * `?matchId=` and `?reset_token=`). Mounted any earlier, the router's write
 * would land after those and restore the old address, putting a
 * password-reset token back into the URL and history (SB-2167).
 */
export async function mountWhenReady(app, router, el) {
  app.use(router);
  await router.isReady();
  return app.mount(el);
}
