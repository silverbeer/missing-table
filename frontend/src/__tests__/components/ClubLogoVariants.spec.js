/**
 * ClubLogo picks the 64px / 128px variant of a hosted crest, keeping the
 * URL's query — stored URLs end in `.png?` or `.png?v=…` (SB-1898).
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import ClubLogo from '@/components/shared/ClubLogo.vue';

const BASE = 'https://proj.supabase.co/storage/v1/object/public/club-logos/300';

const src = (logoUrl, size) =>
  mount(ClubLogo, { props: { logoUrl, name: 'QCM', size } })
    .find('img')
    .attributes('src');

describe('ClubLogo variants', () => {
  it.each([
    ['sm', `${BASE}.png?v=9`, `${BASE}_sm.png?v=9`],
    ['md', `${BASE}.png?v=9`, `${BASE}_md.png?v=9`],
    ['sm', `${BASE}.png?`, `${BASE}_sm.png?`],
    ['sm', `${BASE}.png`, `${BASE}_sm.png`],
    ['xl', `${BASE}.png?v=9`, `${BASE}.png?v=9`],
  ])('%s of %s → %s', (size, logoUrl, expected) => {
    expect(src(logoUrl, size)).toBe(expected);
  });

  it('leaves a JPG alone: no variants are made for it', () => {
    expect(src(`${BASE}.jpg?v=9`, 'sm')).toBe(`${BASE}.jpg?v=9`);
  });

  it('falls back to the base crest when the variant fails to load', async () => {
    const w = mount(ClubLogo, {
      props: { logoUrl: `${BASE}.png?v=9`, name: 'QCM', size: 'sm' },
    });
    await w.find('img').trigger('error');
    expect(w.find('img').attributes('src')).toBe(`${BASE}.png?v=9`);
  });
});
