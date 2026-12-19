/**
 * The hard-coded colour check (SB-2226).
 */
import { describe, expect, it } from 'vitest';
import {
  findColours,
  isException,
  lowered,
  overBaseline,
} from '../../../scripts/check-colours.mjs';

const texts = source => findColours(source).map(f => f.text);

describe('what counts as a hard-coded colour', () => {
  it.each([
    ['color: #b91c1c;', ['#b91c1c']],
    ['background: #fff;', ['#fff']],
    ['border: 1px solid rgb(10, 20, 30);', ['rgb(10, 20, 30)']],
    ['background: rgba(255 0 0 / 50%);', ['rgba(255 0 0 / 50%)']],
    ['background: white;', ['white']],
    ['border: 1px solid red;', ['red']],
    ['class="bg-gray-100 dark:text-red-300"', ['bg-gray-100', 'text-red-300']],
    ['class="hover:bg-white"', ['bg-white']],
  ])('%s', (source, expected) => {
    expect(texts(source)).toEqual(expected);
  });

  it.each([
    'class="bg-card text-fg border-line bg-brand-500 text-danger bg-danger/10"',
    'color: rgb(var(--color-fg) / 0.5);',
    'color: white;',
    'class="text-white bg-black/50"',
    'box-shadow: 0 1px 2px rgba(0, 0, 0, 0.2);',
    'background: rgb(0 0 0 / 40%);',
    'white-space: nowrap;',
    '<path fill="#4285F4" />',
    '&#039; and #team-picker and href="#add-player"',
    "const url = 'https://example.com'; // see #1002",
    '<!-- was #E5E7EB (SB-1008) -->',
    '/* #2A3A57 */',
  ])('leaves alone: %s', source => {
    expect(texts(source)).toEqual([]);
  });

  it('gives the line, past a comment of several lines', () => {
    expect(findColours('/* a\n b */\ncolor: #123456;')).toEqual([
      { line: 3, text: '#123456' },
    ]);
  });

  it('knows the Instagram cards from ordinary components', () => {
    expect(isException('src/components/ig/IgFest.vue')).toBe(true);
    expect(isException('src/components/IgShareCard.vue')).toBe(true);
    expect(isException('src/components/MatchForm.vue')).toBe(false);
  });
});

describe('the baseline', () => {
  it('fails a file above its count, and any count in a new file', () => {
    expect(overBaseline({ a: 3, b: 2, c: 1, d: 0 }, { a: 2, b: 2 })).toEqual([
      'a',
      'c',
    ]);
  });

  it('only goes down, and only for the files in the commit', () => {
    expect(
      lowered({ a: 1, b: 9, c: 1, d: 0 }, { a: 5, b: 2, c: 4, d: 3, gone: 7 }, [
        'a',
        'b',
        'd',
      ])
    ).toEqual({ a: 1, b: 2, c: 4 });
  });
});
