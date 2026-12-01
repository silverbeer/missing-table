/**
 * IgFestMotd — the Fest Match of the Day share card (SB-1930).
 *
 * Mounted through IgShareCard so the motd and matchup pass-through is
 * covered. A pick without a blurb or reasons is still a complete card: the
 * "why" panel is simply not drawn.
 */

import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import IgShareCard from '@/components/IgShareCard.vue';
import { createMockMatch } from '../helpers/matchFactories';

const festMatch = overrides =>
  createMockMatch({
    id: 501,
    tournament_id: 9,
    home_team_name: 'IFA',
    away_team_name: 'AC River',
    age_group_name: 'U17',
    tournament_name: '2026 MLS NEXT Fest',
    tournament_group: 'Pro Player Pathway · Group 2',
    tournament_location: 'Mesa, Arizona',
    location: 'Arizona Athletic Grounds - Field 20',
    scheduled_kickoff: '2026-12-03T03:00:00Z',
    match_date: '2026-12-02',
    ...overrides,
  });

const pick = overrides => ({
  match_date: '2026-12-02',
  age_group: 'U17',
  age_group_id: 5,
  stage: 'ppp',
  stage_label: 'Pro Player Pathway',
  blurb: 'Two unbeaten sides meet for top spot.',
  reasons: [
    { text: 'Both unbeaten in the group', kind: 'form' },
    { text: 'IFA lead the Northeast', kind: 'table' },
    { text: 'AC River scored 9 in two games', kind: 'goals' },
    { text: 'A fourth reason the card has no room for', kind: 'other' },
  ],
  match: festMatch(),
  ...overrides,
});

const side = conference => ({
  dossier: {
    conferences: [
      {
        kind: 'league',
        division: { name: conference, league: 'Homegrown' },
        league: 'Homegrown',
        position: 3,
        table_size: 20,
        wins: 5,
        draws: 1,
        losses: 1,
        gf: 14,
        no_results: false,
      },
    ],
    form: [],
    error: null,
  },
  badges: [],
});

const mountMotd = (props = {}) =>
  mount(IgShareCard, {
    props: {
      match: festMatch(),
      mode: 'preview',
      template: 'fest-motd',
      motd: pick(),
      ...props,
    },
  });

const byTest = (wrapper, id) => wrapper.find(`[data-testid="${id}"]`);

describe('IgFestMotd', () => {
  it('renders a 1080×1920 root', () => {
    const root = mountMotd().find('[data-template="fest-motd"]');
    expect(root.exists()).toBe(true);
    expect(root.classes()).toContain('ig-share-card');

    // jsdom does not apply <style scoped>, so read the size off the source.
    const here = dirname(fileURLToPath(import.meta.url));
    const source = readFileSync(
      resolve(here, '../../components/ig/IgFestMotd.vue'),
      'utf8'
    );
    expect(source).toMatch(
      /\.ig-share-card\s*\{[^}]*width:\s*1080px;[^}]*height:\s*1920px;/
    );
  });

  it('shows the heading, the slot and the day', () => {
    const w = mountMotd();
    expect(byTest(w, 'ig-motd-heading').text()).toContain('Match of the Day');
    expect(byTest(w, 'ig-motd-slot').text()).toBe('U17 · Pro Player Pathway');
    expect(byTest(w, 'ig-motd-day').text()).toBe('WED DEC 2');
  });

  it('shows kickoff in venue time and the group · field line', () => {
    const w = mountMotd();
    expect(byTest(w, 'ig-motd-time').text()).toBe('8:00PM');
    expect(byTest(w, 'ig-motd-venue').text()).toBe(
      'Pro Player Pathway G2 · Arizona Athletic Grounds · Field 20'
    );
  });

  it('shows both teams with their crests and club colours', () => {
    const w = mountMotd();
    expect(byTest(w, 'ig-home-name').text()).toBe('IFA');
    expect(byTest(w, 'ig-away-name').text()).toBe('AC River');
    const home = byTest(w, 'ig-motd-side-home');
    expect(home.find('.crest').attributes('style')).toContain(
      '/logos/blue-stars.png'
    );
    expect(byTest(w, 'ig-motd-ring-home').attributes('style')).toMatch(
      /border-color:\s*(#3B82F6|rgb\(59, 130, 246\))/i
    );
    expect(byTest(w, 'ig-motd-ring-away').attributes('style')).toMatch(
      /border-color:\s*(#EF4444|rgb\(239, 68, 68\))/i
    );
  });

  it('falls back to Fest gold for a club colour that cannot be seen', () => {
    const w = mountMotd({
      match: festMatch({
        home_team_club: { logo_url: null, primary_color: '#0A2240' },
        away_team_club: null,
      }),
    });
    for (const key of ['home', 'away']) {
      expect(byTest(w, `ig-motd-ring-${key}`).attributes('style')).toMatch(
        /border-color:\s*(#F6B637|rgb\(246, 182, 55\))/i
      );
    }
    // No logo: initials stand in for the crest.
    expect(
      byTest(w, 'ig-motd-side-home').find('.crest-initials').exists()
    ).toBe(true);
  });

  it("shows each team's conference and table place from the matchup", () => {
    const w = mountMotd({
      matchup: { home: side('Northeast'), away: side('Frontier') },
    });
    expect(byTest(w, 'ig-motd-conf-home').text()).toBe('Northeast · 3rd of 20');
    expect(byTest(w, 'ig-motd-conf-away').text()).toBe('Frontier · 3rd of 20');
  });

  it('leaves the conference out while the matchup is missing', () => {
    const w = mountMotd({ matchup: null });
    expect(byTest(w, 'ig-motd-conf-home').exists()).toBe(false);
    expect(byTest(w, 'ig-motd-conf-away').exists()).toBe(false);
  });

  it('shows the blurb and at most three reasons', () => {
    const w = mountMotd();
    expect(byTest(w, 'ig-motd-blurb').text()).toBe(
      'Two unbeaten sides meet for top spot.'
    );
    const reasons = w.findAll('[data-testid="ig-motd-reason"]');
    expect(reasons.map(r => r.text().replace('▸', '').trim())).toEqual([
      'Both unbeaten in the group',
      'IFA lead the Northeast',
      'AC River scored 9 in two games',
    ]);
  });

  it('draws no "why" panel for a pick with no blurb and no reasons', () => {
    const w = mountMotd({ motd: pick({ blurb: null, reasons: null }) });
    expect(byTest(w, 'ig-motd-why').exists()).toBe(false);
    // The rest of the card is still there.
    expect(byTest(w, 'ig-motd-heading').exists()).toBe(true);
    expect(byTest(w, 'ig-home-name').text()).toBe('IFA');
    expect(byTest(w, 'ig-motd-time').text()).toBe('8:00PM');
  });

  it('shows reasons alone when there is no blurb, and the blurb alone without reasons', () => {
    const noBlurb = mountMotd({ motd: pick({ blurb: '' }) });
    expect(byTest(noBlurb, 'ig-motd-blurb').exists()).toBe(false);
    expect(noBlurb.findAll('[data-testid="ig-motd-reason"]')).toHaveLength(3);

    const noReasons = mountMotd({ motd: pick({ reasons: [] }) });
    expect(byTest(noReasons, 'ig-motd-blurb').exists()).toBe(true);
    expect(noReasons.findAll('[data-testid="ig-motd-reason"]')).toHaveLength(0);
  });

  it('shrinks long team names rather than overflowing', () => {
    const longName = 'Philadelphia Union Academy Homegrown';
    const w = mountMotd({
      match: festMatch({ home_team_name: longName, away_team_name: 'IFA' }),
    });
    const home = byTest(w, 'ig-home-name');
    const away = byTest(w, 'ig-away-name');
    expect(home.text()).toBe(longName);
    const px = el => parseInt(el.attributes('style').match(/(\d+)px/)[1], 10);
    expect(px(home)).toBeLessThan(px(away));
    expect(px(home)).toBe(35);
  });

  it('still renders the fixture without a pick', () => {
    const w = mountMotd({ motd: null });
    expect(byTest(w, 'ig-motd-heading').exists()).toBe(true);
    expect(byTest(w, 'ig-motd-slot').text()).toBe('U17 · Pro Player Pathway');
    expect(byTest(w, 'ig-motd-why').exists()).toBe(false);
  });

  it('points the footer at the Ranking tab (SB-1933)', () => {
    const w = mountMotd();
    expect(byTest(w, 'ig-motd-footer-eyebrow').text()).toBe(
      'CROSS-CONFERENCE LEADERS · POWER RATING AFTER FEST'
    );
    expect(byTest(w, 'ig-motd-footer-url').text()).toBe(
      'MISSINGTABLE.COM/RANKING'
    );
    expect(w.text()).not.toContain('TRACK EVERY FEST SCORE');

    // The longer URL is set smaller than the other Fest cards' 72px so it
    // fits beside the logo at 1080px; jsdom has no layout, so read the CSS.
    const here = dirname(fileURLToPath(import.meta.url));
    const source = readFileSync(
      resolve(here, '../../components/ig/IgFestMotd.vue'),
      'utf8'
    );
    const size = source.match(/\.gold-url\s*\{[^}]*font-size:\s*(\d+)px/);
    expect(Number(size[1])).toBeLessThanOrEqual(50);
  });

  it('is not handed the pick by IgShareCard for another template', () => {
    const w = mount(IgShareCard, {
      props: {
        match: festMatch(),
        mode: 'preview',
        template: 'fest',
        motd: pick(),
      },
    });
    expect(w.find('[data-template="fest-motd"]').exists()).toBe(false);
  });
});
