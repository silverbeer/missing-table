/**
 * Mount a component with the app's router on an in-memory history (SB-2167).
 *
 * The specs that mount App.vue go through this. The router's address is
 * `path`; assert on `router.currentRoute` for where the app is.
 */
import { mount } from '@vue/test-utils';
import { createMemoryHistory } from 'vue-router';
import { createAppRouter } from '@/router';

export async function mountWithRouter(
  component,
  { path = '/', ...options } = {}
) {
  const router = createAppRouter(createMemoryHistory());
  // A browser keeps window.location in step with the router; the memory
  // history does not, and App / TournamentMatchCenter still read the mocked
  // window.location for some links (SB-2168). Mirror each route into it.
  router.afterEach(to => {
    const q = to.fullPath.indexOf('?');
    const h = to.fullPath.indexOf('#');
    window.location.pathname = to.path;
    window.location.search =
      q === -1 ? '' : to.fullPath.slice(q, h === -1 ? undefined : h);
  });
  await router.push(path);
  await router.isReady();
  const global = options.global || {};
  const wrapper = mount(component, {
    ...options,
    global: { ...global, plugins: [...(global.plugins || []), router] },
  });
  return { wrapper, router };
}
