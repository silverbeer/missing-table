import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import colours from '../../../design/colours.json';
import { outputs, stale } from '../../../scripts/build-colours.mjs';

const luminance = hex => {
  const [r, g, b] = [1, 3, 5].map(i => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

describe('design/colours.json (SB-2227)', () => {
  const { brand, accent, semantic } = colours;

  it('holds six-digit hex colours only', () => {
    const all = [
      ...Object.values(brand),
      ...Object.values(accent),
      ...Object.values(semantic).flatMap(c => [c.light, c.dark]),
    ];
    expect(all.filter(hex => !/^#[0-9a-f]{6}$/.test(hex))).toEqual([]);
  });

  describe.each(['light', 'dark'])('%s', mode => {
    it.each(['fg', 'fg-muted', 'success', 'warning', 'danger'])(
      '%s is readable as text on the page and on a card',
      name => {
        for (const behind of ['surface', 'card']) {
          expect(
            contrast(semantic[name][mode], semantic[behind][mode])
          ).toBeGreaterThanOrEqual(4.5);
        }
      }
    );

    // Striped rows and unselected chips (SB-2258).
    it.each(['fg', 'fg-muted'])('%s is readable on surface-alt', name => {
      expect(
        contrast(semantic[name][mode], semantic['surface-alt'][mode])
      ).toBeGreaterThanOrEqual(4.5);
    });

    it('text is readable on an error panel', () => {
      expect(
        contrast(
          semantic['on-danger-panel'][mode],
          semantic['danger-panel'][mode]
        )
      ).toBeGreaterThanOrEqual(4.5);
    });

    it.each(['danger-solid', 'pitch'])('white is readable on %s', name => {
      expect(contrast('#ffffff', semantic[name][mode])).toBeGreaterThanOrEqual(
        4.5
      );
    });
  });

  it('the toolbar colour in index.html is the brand navy', () => {
    expect(readFileSync('index.html', 'utf8')).toContain(
      `name="theme-color" content="${brand[500]}"`
    );
  });
});

describe('generated colours', () => {
  it('each platform gets the same value', () => {
    const files = outputs(colours);
    const { light, dark } = colours.semantic.line;
    const hex = c => c.slice(1).toUpperCase();
    expect(files['src/colours.css']).toContain('--color-line: 42 58 87;');
    expect(files['design/MtColours.kt']).toContain(
      `val line = Color(0xFF${hex(dark)})`
    );
    expect(files['design/MtColours.swift']).toContain(
      `static let mtLine = mtColour(light: 0x${hex(light)}, dark: 0x${hex(dark)})`
    );
  });

  it('names the files that were edited by hand or not rebuilt', () => {
    const files = outputs(colours);
    expect(stale(colours, file => files[file])).toEqual([]);
    const edited = {
      ...files,
      'src/colours.css': files['src/colours.css'].replace('42 58 87', '0 0 0'),
      'design/MtColours.kt': null,
    };
    expect(stale(colours, file => edited[file])).toEqual([
      'src/colours.css',
      'design/MtColours.kt',
    ]);
  });
});
