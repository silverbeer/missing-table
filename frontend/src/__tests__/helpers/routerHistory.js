/**
 * A real router over memory history, started at `start`, with the session
 * history recorded the way a browser keeps it (SB-2170).
 *
 * For specs that mount TournamentMatchCenter on its own: install `router`
 * as a plugin. `push`, `replace` and `back` are spies on the router's own
 * methods (they still navigate); `entries()` and `path()` are the history
 * the visitor could walk; `forward()` is the browser's Forward button.
 *
 * window.location (a plain object in this suite, see setup.js) follows each
 * navigation, as it does in a browser.
 */
import { vi } from 'vitest';
import { createMemoryHistory } from 'vue-router';
import { createAppRouter } from '@/router';

const mirrorLocation = fullPath => {
  const [pathAndQuery] = fullPath.split('#');
  const at = pathAndQuery.indexOf('?');
  window.location.pathname =
    at === -1 ? pathAndQuery : pathAndQuery.slice(0, at);
  window.location.search = at === -1 ? '' : pathAndQuery.slice(at);
};

export async function routerHistory(start = '/', { mirror = true } = {}) {
  const router = createAppRouter(createMemoryHistory());
  if (mirror) router.afterEach(to => mirrorLocation(to.fullPath));
  router.replace(start);
  await router.isReady();

  const entries = [router.currentRoute.value.fullPath];
  let index = 0;
  const here = () => router.currentRoute.value.fullPath;
  // Where the visitor is. Not the router's currentRoute: vue-router resets
  // that to / when the last app using it unmounts.
  const path = () => entries[index];

  // Back / Forward: the memory history reports how far it moved.
  router.options.history.listen((_to, _from, info) => {
    index = Math.max(0, Math.min(entries.length - 1, index + info.delta));
  });

  const realPush = router.push.bind(router);
  const realReplace = router.replace.bind(router);
  const push = vi.spyOn(router, 'push').mockImplementation(async to => {
    const failure = await realPush(to);
    if (!failure) {
      entries.splice(index + 1);
      entries.push(here());
      index = entries.length - 1;
    }
    return failure;
  });
  const replace = vi.spyOn(router, 'replace').mockImplementation(async to => {
    const failure = await realReplace(to);
    if (!failure) entries[index] = here();
    return failure;
  });
  const back = vi.spyOn(router, 'back');

  return {
    router,
    push,
    replace,
    back,
    forward: () => router.forward(),
    entries: () => entries.slice(),
    path,
  };
}

/**
 * The router alone, at whatever window.location says (the specs set it for
 * a link). For specs that only need TournamentMatchCenter to have a router.
 */
export async function routerAtLocation() {
  const start =
    (window.location.pathname || '/') + (window.location.search || '');
  // Not mirrored back: a spec that never resets window.location must not
  // start its next test where this one ended.
  return (await routerHistory(start, { mirror: false })).router;
}
