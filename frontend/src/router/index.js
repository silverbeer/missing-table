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
  tabRoute('ranking'),
  // Old /ranking links (Fest MOTD cards, Instagram) keep working (SB-2152).
  {
    path: '/ranking',
    redirect: to => ({ path: '/rating', query: to.query, hash: to.hash }),
  },
  tabRoute('add-match'),
  tabRoute('my-club'),
  tabRoute('admin'),
  tabRoute('chat'),
  tabRoute('profile'),
  tabRoute('live'),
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
  await waitUntilReachable(savedPosition.top || 0);
  return savedPosition;
}

/** A router over `history` (`createWebHistory()` in the app, memory in tests). */
export function createAppRouter(history) {
  return createRouter({ history, routes, scrollBehavior });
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
