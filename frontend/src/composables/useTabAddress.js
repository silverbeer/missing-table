import { onUnmounted, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';

/**
 * The address bar of the Tournaments tab (SB-1767, SB-2170): which tournament
 * it names, and one queue for writing it.
 *
 * @param {() => void} onMove - the address changed and not through `write`:
 *   Back, Forward, or a link to another tournament or day. A path outside the
 *   tab is App.vue's: it switches tabs, and this unmounts.
 */
export function useTabAddress(onMove) {
  const route = useRoute();
  const router = useRouter();
  // Async work outlives the component (tab switched, signed out) and must not
  // write the address of a page nobody is on.
  let gone = false;
  onUnmounted(() => {
    gone = true;
  });

  // Index vs detail, from the route's `:id` (anything but a positive id is the
  // index); null outside the tab.
  const current = () => {
    if (route.name !== 'match-center') return null;
    const id = /^\d+$/.test(route.params.id || '')
      ? Number(route.params.id)
      : null;
    return Number.isSafeInteger(id) && id > 0
      ? { kind: 'detail', id }
      : { kind: 'index' };
  };

  // The query of the address, as `?a=b` ('' for none).
  const search = () => {
    const full = route.fullPath;
    const at = full.indexOf('?');
    if (at === -1) return '';
    const hash = full.indexOf('#', at);
    return full.slice(at, hash === -1 ? undefined : hash);
  };

  // Writes run one after another: a router navigation started while another is
  // pending cancels it, and a view change is a push then a replace. `path` may
  // be a function, asked only when its turn comes (null: write nothing), so it
  // reads the address the previous one left.
  let pending = 0;
  let queue = Promise.resolve();
  const navigate = async (method, path) => {
    const target = typeof path === 'function' ? path() : path;
    if (gone || target == null) return;
    try {
      await (method === 'push' ? router.push(target) : router.replace(target));
    } catch (err) {
      console.error('Error updating the address bar:', err);
    }
  };
  /** Resolves once the router has moved, so what follows reads the new address. */
  const write = (method, path) => {
    if (gone) return Promise.resolve();
    pending += 1;
    queue = queue
      .then(() => navigate(method, path))
      .finally(() => {
        pending -= 1;
      });
    return queue;
  };

  watch(
    () => route.fullPath,
    () => {
      if (pending === 0 && !gone) onMove();
    }
  );

  return {
    current,
    search,
    write,
    back: () => router.back(),
    isHere: path => router.resolve(path).fullPath === route.fullPath,
  };
}
