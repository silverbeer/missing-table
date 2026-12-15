/**
 * Mount a component with the app's router on an in-memory history (SB-2167).
 *
 * The specs that mount App.vue go through this, so the router is already
 * installed when SB-2168 starts reading the current tab from the route. The
 * router's address here is `path`; App.vue itself still reads the mocked
 * `window.location`, so callers keep setting that too until SB-2168.
 */
import { mount } from '@vue/test-utils';
import { createMemoryHistory } from 'vue-router';
import { createAppRouter } from '@/router';

export async function mountWithRouter(
  component,
  { path = '/', ...options } = {}
) {
  const router = createAppRouter(createMemoryHistory());
  await router.push(path);
  await router.isReady();
  const global = options.global || {};
  const wrapper = mount(component, {
    ...options,
    global: { ...global, plugins: [...(global.plugins || []), router] },
  });
  return { wrapper, router };
}
