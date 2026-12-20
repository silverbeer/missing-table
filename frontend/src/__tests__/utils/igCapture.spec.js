import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  inlineSvgsAsImages,
  paintedBackground,
  plainColours,
  svgDataUri,
  svgToPng,
  withHtml2canvasBaselineFix,
} from '@/utils/igCapture';

const PNG = 'data:image/png;base64,AAAA';
const fakeRasterize = vi.fn(async () => PNG);

const decode = uri =>
  decodeURIComponent(uri.replace('data:image/svg+xml;charset=utf-8,', ''));

const mesaCard = () => {
  const card = document.createElement('div');
  card.innerHTML = `
    <div class="band"></div>
    <svg class="abs" width="1080" height="340" viewBox="0 0 1080 340"
         style="left: 0px; top: 740px; transition: all" aria-hidden="true">
      <path d="M0 70 L1080 70 L1080 340 L0 340 Z" fill="#6B2747" style="transition: all" />
    </svg>`;
  document.body.appendChild(card);
  return card;
};

afterEach(() => {
  document.body.innerHTML = '';
  document.head
    .querySelectorAll('style[data-ig-capture]')
    .forEach(s => s.remove());
});

describe('svgDataUri (SB-1916)', () => {
  it('keeps the drawing and its fills', () => {
    const svg = mesaCard().querySelector('svg');
    const markup = decode(svgDataUri(svg));
    expect(markup).toContain('xmlns="http://www.w3.org/2000/svg"');
    expect(markup).toContain('fill="#6B2747"');
    expect(markup).toContain('viewBox="0 0 1080 340"');
  });

  it('drops inlined styles and classes, which render as an empty image', () => {
    const svg = mesaCard().querySelector('svg');
    const markup = decode(svgDataUri(svg));
    expect(markup).not.toContain('style=');
    expect(markup).not.toContain('class=');
  });

  it('leaves the original element untouched', () => {
    const svg = mesaCard().querySelector('svg');
    svgDataUri(svg);
    expect(svg.getAttribute('style')).toContain('top: 740px');
  });
});

describe('inlineSvgsAsImages (SB-1916, SB-2110)', () => {
  it('replaces each svg with a positioned background-image div', async () => {
    const card = mesaCard();
    await inlineSvgsAsImages(card, { rasterize: fakeRasterize });
    expect(card.querySelector('svg')).toBeNull();
    const div = card.querySelector('[aria-hidden="true"]');
    expect(div.tagName).toBe('DIV');
    expect(div.style.top).toBe('740px');
    expect(div.style.width).toBe('1080px');
    expect(div.style.height).toBe('340px');
    // Only the box is carried over, not html2canvas's inlined styles.
    expect(div.getAttribute('style')).not.toContain('transition');
  });

  it('paints a PNG, never the SVG itself, which taints the canvas in Safari', async () => {
    const card = mesaCard();
    const rasterize = vi.fn(async () => PNG);
    await inlineSvgsAsImages(card, { rasterize });
    const div = card.querySelector('[aria-hidden="true"]');
    expect(div.style.backgroundImage).toContain(PNG);
    expect(div.getAttribute('style')).not.toContain('image/svg+xml');
    const [uri, width, height] = rasterize.mock.calls[0];
    expect(uri).toMatch(/^data:image\/svg\+xml/);
    expect(width).toBe(1080);
    expect(height).toBe(340);
  });

  it('drops a drawing it cannot rasterise rather than failing the card', async () => {
    const card = mesaCard();
    await inlineSvgsAsImages(card, { rasterize: async () => null });
    expect(card.querySelector('svg')).toBeNull();
    const div = card.querySelector('[aria-hidden="true"]');
    expect(div.style.backgroundImage).toBe('');
    expect(div.getAttribute('style')).not.toContain('image/svg+xml');
  });

  it('leaves other elements alone', async () => {
    const card = mesaCard();
    await inlineSvgsAsImages(card, { rasterize: fakeRasterize });
    expect(card.querySelector('.band')).not.toBeNull();
  });
});

describe('svgToPng (SB-2110)', () => {
  it('returns null for an empty box', async () => {
    expect(await svgToPng('data:image/svg+xml,x', 0, 10)).toBeNull();
  });

  it('returns null instead of throwing when the image will not load', async () => {
    const OrigImage = globalThis.Image;
    globalThis.Image = class {
      set src(_v) {
        queueMicrotask(() => this.onerror(new Error('nope')));
      }
    };
    try {
      expect(await svgToPng('data:image/svg+xml,x', 10, 10)).toBeNull();
    } finally {
      globalThis.Image = OrigImage;
    }
  });

  it('returns null when the canvas is tainted', async () => {
    const OrigImage = globalThis.Image;
    globalThis.Image = class {
      set src(_v) {
        queueMicrotask(() => this.onload());
      }
    };
    const getContext = vi
      .spyOn(HTMLCanvasElement.prototype, 'getContext')
      .mockReturnValue({ drawImage: () => {} });
    const toDataURL = vi
      .spyOn(HTMLCanvasElement.prototype, 'toDataURL')
      .mockImplementation(() => {
        throw new DOMException('The operation is insecure.', 'SecurityError');
      });
    try {
      expect(await svgToPng('data:image/svg+xml,x', 10, 10)).toBeNull();
    } finally {
      globalThis.Image = OrigImage;
      getContext.mockRestore();
      toDataURL.mockRestore();
    }
  });

  it('returns the PNG data URI of the drawn image', async () => {
    const OrigImage = globalThis.Image;
    globalThis.Image = class {
      set src(_v) {
        queueMicrotask(() => this.onload());
      }
    };
    const drawImage = vi.fn();
    const getContext = vi
      .spyOn(HTMLCanvasElement.prototype, 'getContext')
      .mockReturnValue({ drawImage });
    const toDataURL = vi
      .spyOn(HTMLCanvasElement.prototype, 'toDataURL')
      .mockReturnValue(PNG);
    try {
      expect(await svgToPng('data:image/svg+xml,x', 1080, 340)).toBe(PNG);
      expect(drawImage).toHaveBeenCalledWith(
        expect.anything(),
        0,
        0,
        1080,
        340
      );
      expect(toDataURL).toHaveBeenCalledWith('image/png');
    } finally {
      globalThis.Image = OrigImage;
      getContext.mockRestore();
      toDataURL.mockRestore();
    }
  });
});

describe('withHtml2canvasBaselineFix (SB-1916)', () => {
  it('holds the probe-img rule only while the capture runs', async () => {
    let during = 0;
    const out = await withHtml2canvasBaselineFix(async () => {
      during = document.head.querySelectorAll('style[data-ig-capture]').length;
      return 'canvas';
    });
    expect(out).toBe('canvas');
    expect(during).toBe(1);
    expect(
      document.head.querySelectorAll('style[data-ig-capture]')
    ).toHaveLength(0);
  });

  it('removes the rule when the capture fails', async () => {
    await expect(
      withHtml2canvasBaselineFix(async () => {
        throw new Error('boom');
      })
    ).rejects.toThrow('boom');
    expect(
      document.head.querySelectorAll('style[data-ig-capture]')
    ).toHaveLength(0);
  });
});

describe('plainColours (SB-2234)', () => {
  let toRgba;
  beforeEach(() => {
    toRgba = vi.fn(() => 'rgba(1, 2, 3, 0.5)');
  });

  it('rewrites the colours html2canvas cannot read, on every element', () => {
    const root = document.createElement('div');
    root.innerHTML = '<p><b>U15</b></p>';
    const b = root.querySelector('b');
    // Stubbed: happy-dom drops colours it does not know.
    const styles = new Map([
      [root, { 'background-color': 'oklab(0.4 0.1 0.1 / 0.5)' }],
      [b, { 'box-shadow': '0 1px 2px oklch(0.4 0.1 90 / 0.5)' }],
    ]);
    vi.spyOn(window, 'getComputedStyle').mockImplementation(el => ({
      getPropertyValue: name => styles.get(el)?.[name] ?? '',
    }));

    plainColours(root, { toRgba });
    vi.restoreAllMocks();

    expect(root.style.backgroundColor).toBe('rgba(1, 2, 3, 0.5)');
    expect(b.style.boxShadow).toBe('0 1px 2px rgba(1, 2, 3, 0.5)');
    expect(toRgba).toHaveBeenCalledWith('oklab(0.4 0.1 0.1 / 0.5)');
  });

  it('leaves plain colours alone', () => {
    const root = document.createElement('div');
    root.style.color = 'rgb(10, 20, 30)';
    document.body.appendChild(root);

    plainColours(root, { toRgba });

    expect(toRgba).not.toHaveBeenCalled();
    expect(root.style.color).toBe('rgb(10, 20, 30)');
    root.remove();
  });
});

describe('paintedBackground (SB-2109)', () => {
  afterEach(() => {
    document.body.innerHTML = '';
  });

  it("uses the nearest ancestor's colour when the element has none", () => {
    document.body.innerHTML =
      '<div id="panel" style="background-color: rgb(26, 34, 53)"><div><div id="el"></div></div></div>';
    expect(paintedBackground(document.getElementById('el'))).toBe(
      'rgb(26, 34, 53)'
    );
  });

  it("prefers the element's own colour", () => {
    document.body.innerHTML =
      '<div style="background-color: rgb(1, 2, 3)"><div id="el" style="background-color: rgb(9, 9, 9)"></div></div>';
    expect(paintedBackground(document.getElementById('el'))).toBe(
      'rgb(9, 9, 9)'
    );
  });

  it('is null when nothing is painted', () => {
    document.body.innerHTML = '<div id="el"></div>';
    expect(paintedBackground(document.getElementById('el'))).toBeNull();
  });
});
