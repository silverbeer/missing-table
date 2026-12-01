/**
 * TournamentMotdBanner — Share to Instagram (SB-1930).
 *
 * The Fest Match of the Day card is a Fest card, and generating one needs a
 * signed-in viewer: the button shows only for both.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import TournamentMotdBanner from '@/components/TournamentMotdBanner.vue';

const pick = (tournamentName = '2026 MLS NEXT Fest') => ({
  match_date: '2026-12-02',
  blurb: null,
  reasons: null,
  match: {
    id: 501,
    tournament_name: tournamentName,
    home_team: { id: 1, name: 'IFA' },
    away_team: { id: 2, name: 'AC River' },
    home_score: null,
    away_score: null,
  },
});

const share = w => w.find('[data-testid="motd-share"]');

describe('TournamentMotdBanner share', () => {
  it('offers the share to a signed-in viewer of a Fest pick', async () => {
    const w = mount(TournamentMotdBanner, {
      props: { pick: pick(), canShare: true },
    });
    expect(share(w).exists()).toBe(true);
    await share(w).trigger('click');
    expect(w.emitted('share')[0][0].id).toBe(501);
    expect(w.emitted('select-match')).toBeUndefined();
  });

  it('hides it from a visitor who is not signed in', () => {
    const w = mount(TournamentMotdBanner, { props: { pick: pick() } });
    expect(share(w).exists()).toBe(false);
  });

  it('hides it outside the Fest, which has no Match of the Day card', () => {
    const w = mount(TournamentMotdBanner, {
      props: { pick: pick('2026 Generation adidas Cup'), canShare: true },
    });
    expect(share(w).exists()).toBe(false);
  });
});
