import { describe, it, expect } from 'vitest';
import {
  MT_KIT,
  brandedKit,
  defaultKit,
  kitFrom,
  kitFromCrest,
  kitFromPixels,
} from '@/utils/clubKit';

const pixels = (...runs) =>
  runs.flatMap(([rgba, n]) => Array.from({ length: n }, () => rgba).flat());

describe('clubKit (SB-2222)', () => {
  it('wears the darker club colour and trims with the other', () => {
    expect(
      brandedKit({ primary_color: '#B38B00', secondary_color: '#1E3A8A' })
    ).toEqual({
      base: '#1E3A8A',
      trim: '#B38B00',
      ink: '#FFFFFF',
    });
  });

  it('treats the seeded grey as no colours at all', () => {
    expect(
      brandedKit({ primary_color: '#6B7280', secondary_color: '#374151' })
    ).toBeNull();
    expect(brandedKit({})).toBeNull();
    expect(brandedKit({ primary_color: 'navy' })).toBeNull();
  });

  it('never picks a trim that disappears into the shirt', () => {
    expect(kitFrom('#101040', '#121244').trim).toBe('#FFFFFF');
  });

  it('puts dark numbers on a light shirt', () => {
    expect(kitFrom('#FFE45C').ink).toBe('#0F172A');
  });

  it('reads a small strong colour over a large white ground', () => {
    const kit = kitFromPixels(
      pixels(
        [[255, 255, 255, 255], 900],
        [[200, 20, 30, 255], 60],
        [[0, 0, 0, 0], 300]
      )
    );
    expect(kit.base).toBe('#C8141E');
  });

  it('has no answer for a crest with no colour, or one that cannot load', async () => {
    expect(
      kitFromPixels(pixels([[255, 255, 255, 255], 50], [[20, 20, 20, 255], 50]))
    ).toBeNull();
    expect(await kitFromCrest(null)).toBeNull();
  });

  it('falls back to MT colours', () => {
    expect(defaultKit()).toMatchObject(MT_KIT);
  });
});
