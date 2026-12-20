/**
 * html2canvas helpers for the Instagram share cards (SB-1916).
 *
 * html2canvas drops inline <svg> on our cards: the Fest mesa silhouettes
 * were on screen but missing from every exported PNG, so the sun hung over
 * an empty dark sky. Swapping each SVG in the capture clone for a PNG of the
 * same drawing renders it as an ordinary image, which html2canvas draws.
 */

const SVG_NS = 'http://www.w3.org/2000/svg';

/**
 * A data URI for one SVG element's markup. Inline styles and classes are
 * dropped: in the capture clone html2canvas has written every computed style
 * onto each element, and that markup renders as an empty image. The Fest
 * SVGs draw with presentation attributes (`fill`), which are kept.
 */
export function svgDataUri(svg) {
  const copy = svg.cloneNode(true);
  for (const node of [copy, ...copy.querySelectorAll('*')]) {
    node.removeAttribute('style');
    node.removeAttribute('class');
  }
  copy.setAttribute('xmlns', SVG_NS);
  const markup = new XMLSerializer().serializeToString(copy);
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(markup)}`;
}

/**
 * Draw an SVG data URI onto a canvas of `width` x `height` and return it as a
 * PNG data URI, or null if it cannot be drawn (SB-2110).
 *
 * WebKit (Safari, every iPhone browser) counts an SVG image drawn inside the
 * html2canvas capture as cross-origin and taints the canvas, so the export's
 * `toBlob()` threw "SecurityError: The operation is insecure" and Download
 * PNG / Copy failed on every Fest card. A PNG never taints. If this scratch
 * canvas is tainted itself, `toDataURL()` throws here instead, and the caller
 * drops the drawing rather than the whole card.
 */
export async function svgToPng(uri, width, height) {
  try {
    if (!(width > 0) || !(height > 0)) return null;
    const img = new Image();
    await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = reject;
      img.src = uri;
    });
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(width);
    canvas.height = Math.round(height);
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/png');
  } catch {
    return null;
  }
}

/**
 * Replace every <svg> under `root` with a <div> painting it as a CSS
 * background image, at the same position and size. A background image, not
 * an <img>, because that is what the crests and lockup already use and
 * html2canvas draws them. Only the box is carried over: in the capture clone
 * html2canvas has inlined every computed style onto the element (down to
 * `transition: all`), and copying that onto the div left it unpainted.
 *
 * The image is a PNG rasterised from the SVG, never the SVG itself: an SVG
 * image taints the canvas in WebKit (SB-2110). An SVG that cannot be
 * rasterised is removed, so the card still exports, just without it.
 * Resolves once every image is ready.
 */
export async function inlineSvgsAsImages(root, { rasterize = svgToPng } = {}) {
  const doc = root.ownerDocument;
  const view = doc.defaultView || window;
  const pending = [...root.querySelectorAll('svg')].map(async svg => {
    const uri = svgDataUri(svg);
    const cs = view.getComputedStyle(svg);
    // The computed size, or the width/height attributes where there is no
    // layout to compute one from.
    const size = (prop, attr) =>
      /px$/.test(cs[prop]) ? cs[prop] : `${svg.getAttribute(attr) || 0}px`;
    const width = size('width', 'width');
    const height = size('height', 'height');
    const box = [
      `position: ${cs.position}`,
      `left: ${cs.left}`,
      `top: ${cs.top}`,
      `width: ${width}`,
      `height: ${height}`,
    ];
    const png = await rasterize(uri, parseFloat(width), parseFloat(height));
    const div = doc.createElement('div');
    div.setAttribute('aria-hidden', 'true');
    div.style.cssText = (
      png
        ? [
            ...box,
            `background-image: url("${png}")`,
            'background-size: 100% 100%',
            'background-repeat: no-repeat',
          ]
        : box
    ).join('; ');
    svg.replaceWith(div);
  });
  await Promise.all(pending);
}

/**
 * html2canvas finds each font's baseline by appending a hidden div to the
 * page body holding a 1×1 <img> beside a text span, and reading the img's
 * offsetTop. Tailwind's preflight makes every <img> `display: block`, so the
 * img drops to its own line, the measured baseline is a full line too low,
 * and every word on the exported card was drawn ~15px below where the page
 * shows it: names spilled off their plates, "U15" sat on its badge's edge.
 * This rule puts that probe img back inline for the length of one capture.
 */
const BASELINE_FIX_CSS =
  'body > div > img[width="1"][height="1"] { display: inline !important; }';

export async function withHtml2canvasBaselineFix(capture) {
  const style = document.createElement('style');
  style.setAttribute('data-ig-capture', '');
  style.textContent = BASELINE_FIX_CSS;
  document.head.appendChild(style);
  try {
    return await capture();
  } finally {
    style.remove();
  }
}

/** The computed styles html2canvas reads colours from. */
const COLOUR_PROPERTIES = [
  'color',
  'background-color',
  'background-image',
  'border-top-color',
  'border-right-color',
  'border-bottom-color',
  'border-left-color',
  'box-shadow',
  'text-shadow',
  'text-decoration-color',
  '-webkit-text-stroke-color',
];
const MODERN_COLOUR = /\b(?:oklab|oklch|lab|lch|color)\([^()]*\)/g;

/** Any colour the browser knows, as rgba(): what a canvas paints for it. */
function canvasRgba(colour) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = colour;
  ctx.fillRect(0, 0, 1, 1);
  const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
  return `rgba(${r}, ${g}, ${b}, ${+(a / 255).toFixed(3)})`;
}

/**
 * Rewrite oklab() and the like as rgba() on `root` and everything in it, for
 * html2canvas's `onclone` (SB-2234). Tailwind 4 makes every see-through colour
 * (`bg-green-900/50`) an oklab one, and html2canvas throws on those, so no
 * image comes out at all.
 */
export function plainColours(root, { toRgba = canvasRgba } = {}) {
  const view = root.ownerDocument.defaultView || window;
  for (const el of [root, ...root.querySelectorAll('*')]) {
    const computed = view.getComputedStyle(el);
    for (const property of COLOUR_PROPERTIES) {
      const value = computed.getPropertyValue(property);
      const plain = value.replace(MODERN_COLOUR, colour => toRgba(colour));
      if (plain !== value) el.style.setProperty(property, plain, 'important');
    }
  }
}

const TRANSPARENT = /^(transparent|rgba\(\s*0,\s*0,\s*0,\s*0\s*\))$/i;

/**
 * The colour actually painted behind `el`: its own background, else the
 * nearest ancestor's that is not transparent, else null (SB-2109). A capture
 * filled with it has no see-through gaps between its sections, and matches
 * the panel it sits on in light and dark mode.
 */
export function paintedBackground(el) {
  for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
    const color = getComputedStyle(node).backgroundColor;
    if (color && !TRANSPARENT.test(color.trim()))
      return color.replace(MODERN_COLOUR, canvasRgba);
  }
  return null;
}
