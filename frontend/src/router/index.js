/**
 * The web app's router (SB-2167, epic "MT — Web Navigation").
 *
 * Slice 1 installs the router and nothing else: a single catch-all route,
 * so every address still reaches App.vue exactly as before. App.vue keeps
 * reading `window.location` and switching `currentTab` itself until SB-2168
 * gives each tab a route; later slices move the deep links over one by one.
 */
import { createRouter } from 'vue-router';

/** Renders nothing: App.vue still draws every screen until SB-2168. */
const AppShell = { name: 'AppShell', render: () => null };

export const routes = [
  { path: '/:pathMatch(.*)*', name: 'app', component: AppShell },
];

/** A router over `history` (`createWebHistory()` in the app, memory in tests). */
export function createAppRouter(history) {
  return createRouter({ history, routes });
}

/**
 * Mount `app` only after the router's first navigation has finished.
 *
 * The first navigation ends by writing the address the page loaded with back
 * into the browser. App.vue rewrites the address while it mounts: `/ranking`
 * becomes `/rating`, and `?matchId=` and `?reset_token=` are stripped. Mounted
 * any earlier, the router's write would land after those and restore the old
 * address, putting a password-reset token back into the URL and history.
 */
export async function mountWhenReady(app, router, el) {
  app.use(router);
  await router.isReady();
  return app.mount(el);
}
