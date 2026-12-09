import { afterEach, describe, expect, it } from 'vitest';
import {
  inlineSvgsAsImages,
  paintedBackground,
  svgDataUri,
  withHtml2canvasBaselineFix,
} from '@/utils/igCapture';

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

describe('inlineSvgsAsImages (SB-1916)', () => {
  it('replaces each svg with a positioned background-image div', async () => {
    const card = mesaCard();
    await inlineSvgsAsImages(card);
    expect(card.querySelector('svg')).toBeNull();
    const div = card.querySelector('[aria-hidden="true"]');
    expect(div.tagName).toBe('DIV');
    expect(div.style.backgroundImage).toContain('data:image/svg+xml');
    expect(div.style.top).toBe('740px');
    expect(div.style.width).toBe('1080px');
    expect(div.style.height).toBe('340px');
    // Only the box is carried over, not html2canvas's inlined styles.
    expect(div.getAttribute('style')).not.toContain('transition');
  });

  it('leaves other elements alone', async () => {
    const card = mesaCard();
    await inlineSvgsAsImages(card);
    expect(card.querySelector('.band')).not.toBeNull();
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
