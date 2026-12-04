/**
 * LandingPreview.vue — the public landing's feature grid (SB-2013).
 * Public page: generic words only, never the league's own.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import LandingPreview from '@/components/LandingPreview.vue';

describe('LandingPreview features', () => {
  it('lists what MT does', () => {
    const w = mount(LandingPreview);
    const titles = w
      .findAll('[data-testid="landing-features"] li p:first-child')
      .map(p => p.text());
    expect(titles).toEqual([
      'Live standings',
      'Scores & schedules',
      'Tournaments',
      'Club rankings',
      'Rosters & team management',
      'Live match notifications',
      'iPhone & Android apps (beta)',
      'Discord, Slack & Telegram',
    ]);
  });

  it('never names the league on this public page', () => {
    const text = mount(LandingPreview).text().toLowerCase();
    for (const word of ['mls', 'homegrown', 'academy']) {
      expect(text).not.toContain(word);
    }
  });
});
