/**
 * Poll while the page is visible; pause while it is hidden (SB-2285).
 *
 * A background tab polling every 30 s was most of the API's traffic, nearly
 * all of it learning that nothing had changed. While the tab is hidden the
 * timer stops; when it comes back, `fn` runs at once so the page is current,
 * then the timer resumes.
 *
 * @param {() => unknown} fn called immediately on start, then every `ms`
 * @param {number} ms interval while visible
 * @param {Document} [doc] the document to watch (tests pass their own)
 * @returns {{ start: () => void, stop: () => void }}
 */
export function pollWhileVisible(fn, ms, doc = globalThis.document) {
  let timer = null;
  let running = false;

  const visible = () => !doc || doc.visibilityState !== 'hidden';
  const arm = () => {
    if (!timer) timer = setInterval(fn, ms);
  };
  const disarm = () => {
    if (timer) {
      clearInterval(timer);
      timer = null;
    }
  };
  const onVisibility = () => {
    if (!running) return;
    if (visible()) {
      fn();
      arm();
    } else {
      disarm();
    }
  };

  return {
    start() {
      if (running) return;
      running = true;
      doc?.addEventListener('visibilitychange', onVisibility);
      fn();
      if (visible()) arm();
    },
    stop() {
      running = false;
      disarm();
      doc?.removeEventListener('visibilitychange', onVisibility);
    },
  };
}
