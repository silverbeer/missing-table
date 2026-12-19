import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const files = readdirSync('src', { recursive: true, withFileTypes: true })
  .filter(e => e.isFile() && /\.(vue|css)$/.test(e.name))
  .map(e => join(e.parentPath, e.name));

describe('what covers what (SB-900)', () => {
  it('is in order, lowest first', () => {
    const css = readFileSync('src/style.css', 'utf8');
    const scale = [...css.matchAll(/--z-([\w-]+): (\d+);/g)];
    expect(scale.map(m => m[1])).toEqual([
      'sticky',
      'nav',
      'banner',
      'overlay',
      'overlay-top',
      'toast',
    ]);
    const levels = scale.map(m => Number(m[2]));
    expect(levels).toEqual([...new Set(levels)].sort((a, b) => a - b));
  });

  // A dialog with its own number is how the nav came to cover the close button.
  it('no component picks its own number above 20', () => {
    const own = files.flatMap(file =>
      [
        ...readFileSync(file, 'utf8').matchAll(
          /z-index:\s*(\d+)|(?<![\w-])z-(?:\[)?(\d+)/g
        ),
      ]
        .filter(m => Number(m[1] ?? m[2]) > 20)
        .map(m => `${file}: ${m[0]}`)
    );
    expect(own).toEqual([]);
  });
});
