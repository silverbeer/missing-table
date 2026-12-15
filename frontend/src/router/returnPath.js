/**
 * Where a signed-out visitor was going, kept across sign-in (SB-2169).
 *
 * A password sign-in never leaves the page, so the address is still there
 * afterwards. Google's sign-in does: it comes back to /auth/callback, so the
 * address is kept in sessionStorage for that round trip and taken once.
 */
const RETURN_PATH_KEY = 'mt_return_path';

export function storeReturnPath(path) {
  try {
    window.sessionStorage.setItem(RETURN_PATH_KEY, path);
  } catch {
    // Storage blocked: sign-in still works, it just lands on the default tab.
  }
}

/**
 * The stored address, if it is one of this app's own pages; null otherwise.
 * Read once: the key is removed either way, so a stale path never outlives
 * the sign-in that stored it.
 *
 * Only a same-origin path that names a real route is returned: never another
 * site (`//evil.test`, `https://…`) and never an address the catch-all would
 * have to swallow.
 */
export function takeReturnPath(router) {
  let path;
  try {
    path = window.sessionStorage.getItem(RETURN_PATH_KEY);
    window.sessionStorage.removeItem(RETURN_PATH_KEY);
  } catch {
    return null;
  }
  return isAppPath(router, path) ? path : null;
}

export function isAppPath(router, path) {
  if (typeof path !== 'string' || !path.startsWith('/')) return false;
  // Protocol-relative (//host) and backslash tricks (/\host) leave the site.
  if (path.startsWith('//') || path.startsWith('/\\')) return false;
  try {
    const resolved = router.resolve(path);
    return resolved.matched.length > 0 && resolved.name !== 'not-found';
  } catch {
    return false;
  }
}
