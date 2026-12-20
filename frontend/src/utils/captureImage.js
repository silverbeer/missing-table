/**
 * Draw part of the page as a PNG (SB-2274). SnapDOM in place of html2canvas.
 *
 * html2canvas re-implements CSS layout in a canvas, which is why it needed
 * the workarounds in utils/igCapture.js: inline <svg> it dropped, a baseline
 * probe that Tailwind's preflight broke, and oklab() colours it threw on.
 * SnapDOM clones the element into an SVG <foreignObject> and lets the browser
 * lay it out, so the PNG is what the page shows.
 */
import { snapdom } from '@zumer/snapdom';

/**
 * A PNG Blob of `el`.
 * - `width` / `height`: the output size in pixels; omit both to use the
 *   element's own size times `scale`.
 * - `backgroundColor`: what shows through transparent areas; null keeps
 *   them transparent.
 * - `onclone(el)`: last changes to the detached copy that is drawn.
 *
 * An element marked `data-capture="exclude"` (a Follow button, a tab bar) is
 * left out of the picture, and the layout closes up around it.
 */
export async function captureBlob(
  el,
  { width, height, scale = 1, backgroundColor = null, onclone } = {}
) {
  const plugins = onclone
    ? [{ name: 'mt-onclone', afterClone: ctx => onclone(ctx.clone) }]
    : [];
  const capture = await snapdom(el, {
    width,
    height,
    scale,
    // The file's pixels are the ones asked for, whatever the screen.
    dpr: 1,
    backgroundColor,
    embedFonts: 'auto',
    excludeMode: 'remove',
    plugins,
  });
  return capture.toBlob({ format: 'png' });
}
