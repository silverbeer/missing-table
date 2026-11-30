/**
 * Getting a generated PNG off the page, on desktop and on a phone (SB-1923).
 *
 * Desktop: a download link. Phones: the share sheet, which offers "Save
 * Image" (to Photos) and Instagram itself — a download on an iPhone lands in
 * the Files app, where nobody finds it to post.
 */

/**
 * How long a blob URL outlives its download link. WebKit starts the
 * download after click() returns, so revoking straight away cancels it — the
 * iPhone Safari bug (WebKit 185531, 211234). A minute is plenty.
 */
export const REVOKE_DELAY_MS = 60_000;

/** Download a blob through a temporary link. */
export function downloadBlob(blob, filename, { doc = document } = {}) {
  const url = URL.createObjectURL(blob);
  const a = doc.createElement('a');
  a.href = url;
  a.download = filename;
  doc.body.appendChild(a);
  a.click();
  doc.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), REVOKE_DELAY_MS);
}

/**
 * Whether to hand images to the share sheet instead of downloading them:
 * a touch device whose browser can share a PNG file. Desktop browsers that
 * can share files still download — that's what a desktop user expects.
 */
export function prefersShareSheet({
  nav = globalThis.navigator,
  win = globalThis.window,
} = {}) {
  if (!nav?.canShare || !win?.matchMedia) return false;
  if (!win.matchMedia('(pointer: coarse)').matches) return false;
  try {
    const probe = new File([''], 'card.png', { type: 'image/png' });
    return nav.canShare({ files: [probe] });
  } catch {
    return false;
  }
}

/**
 * Open the share sheet for a file.
 * Resolves 'shared' or 'cancelled' (the person closed the sheet), or
 * 'needs-tap' when the browser refused because the tap that started this is
 * too old — Safari only lets a share run shortly after a tap, and drawing
 * the card can take longer. The caller then asks for a second tap and shares
 * the same file at once. Any other failure rejects.
 */
export async function shareFile(file, { nav = globalThis.navigator } = {}) {
  try {
    await nav.share({ files: [file] });
    return 'shared';
  } catch (err) {
    if (err?.name === 'AbortError') return 'cancelled';
    if (err?.name === 'NotAllowedError') return 'needs-tap';
    throw err;
  }
}
