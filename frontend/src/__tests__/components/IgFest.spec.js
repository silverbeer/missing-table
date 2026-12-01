/**
 * IgFest — the Fest Story share card (SB-1883).
 *
 * Mounted through IgShareCard so the matchup prop pass-through is covered.
 * The default fixture has no matchup: that is the loading / failed state,
 * and the card must still be complete without it.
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
    home_team_name: 'IFA',
    away_team_name: 'AC River',
    age_group_name: 'U15',
    tournament_name: '2026 MLS NEXT Fest',
    tournament_group: 'Showcase · Group 17',
    tournament_location: 'Mesa, Arizona',
    location: 'Arizona Athletic Grounds - Field 20',
    scheduled_kickoff: '2026-12-11T03:00:00Z',
    match_date: '2026-12-10',
    ...overrides,
  });

const conf = (name, league, overrides = {}) => ({
  kind: 'league',
  division: { name, league },
  league,
  position: 9,
  table_size: 20,
  wins: 3,
  draws: 1,
  losses: 3,
  gf: 13,
  no_results: false,
  ...overrides,
});

const results = rs => rs.map(result => ({ result, score: '1-0' }));

// Shape of GET /api/matches/{id}/matchup; form is newest first.
const matchup = () => ({
  home: {
    dossier: {
      conferences: [conf('Northeast', 'Homegrown')],
      form: results(['D', 'W', 'W', 'W', 'W']),
      error: null,
    },
    badges: [],
  },
  away: {
    dossier: {
      conferences: [
        conf('Frontier', 'Homegrown', {
          position: 9,
          table_size: 9,
          wins: 0,
          draws: 1,
          losses: 3,
          gf: 1,
        }),
      ],
      form: results(['D', 'D', 'L', 'L', 'L']),
      error: null,
    },
    badges: [],
  },
});

const mountFest = (props = {}) =>
  mount(IgShareCard, {
    props: {
      match: festMatch(),
      mode: 'preview',
      template: 'fest',
      ...props,
    },
  });

const byTest = (wrapper, id) => wrapper.find(`[data-testid="${id}"]`);

describe('IgFest', () => {
  it('renders a 1080×1920 fest root', () => {
    const root = mountFest().find('[data-template="fest"]');
    expect(root.exists()).toBe(true);
    expect(root.classes()).toContain('ig-share-card');

    // jsdom does not apply <style scoped>, so read the size off the source.
    const here = dirname(fileURLToPath(import.meta.url));
    const source = readFileSync(
      resolve(here, '../../components/ig/IgFest.vue'),
      'utf8'
    );
    expect(source).toMatch(
      /\.ig-share-card\s*\{[^}]*width:\s*1080px;[^}]*height:\s*1920px;/
    );
  });

  it('shows the desert sun variant without a photo', () => {
    const w = mountFest({ matchup: matchup() });
    expect(byTest(w, 'ig-fest-sun').exists()).toBe(true);
    expect(byTest(w, 'ig-photo').exists()).toBe(false);
    expect(byTest(w, 'ig-fest-date').text()).toBe('DEC 10');
    expect(byTest(w, 'ig-fest-time').text()).toBe('THU · 8:00PM');
    expect(byTest(w, 'ig-fest-venue').text()).toBe(
      'Showcase G17 · Arizona Athletic Grounds · Field 20'
    );
    expect(byTest(w, 'ig-fest-age').text()).toBe('U15');
  });

  it('shows the photo variant with a photo, and no stat panels', () => {
    const w = mountFest({ photoSrc: 'blob:photo', matchup: matchup() });
    const photo = byTest(w, 'ig-photo');
    expect(photo.exists()).toBe(true);
    expect(photo.attributes('style')).toContain('blob:photo');
    expect(byTest(w, 'ig-fest-sun').exists()).toBe(false);
    expect(byTest(w, 'ig-fest-date').text()).toBe('THU DEC 10 · 8:00PM');
    expect(byTest(w, 'ig-fest-stats-home').exists()).toBe(false);
    expect(byTest(w, 'ig-fest-banner').exists()).toBe(false);
    expect(byTest(w, 'ig-home-name').text()).toBe('IFA');
    expect(byTest(w, 'ig-away-name').text()).toBe('AC River');
  });

  it('names the shared league in the eyebrow once the matchup loads', () => {
    expect(byTest(mountFest(), 'ig-fest-eyebrow').text()).toBe(
      'MLS NEXT Fest Matchup'
    );
    expect(
      byTest(mountFest({ matchup: matchup() }), 'ig-fest-eyebrow').text()
    ).toBe('MLS NEXT Homegrown Matchup');
  });

  it('hides the stat panels and banner while the matchup is null', () => {
    const w = mountFest();
    expect(byTest(w, 'ig-fest-stats-home').exists()).toBe(false);
    expect(byTest(w, 'ig-fest-stats-away').exists()).toBe(false);
    expect(byTest(w, 'ig-fest-banner').exists()).toBe(false);
    // Still a complete card.
    expect(byTest(w, 'ig-home-name').text()).toBe('IFA');
    expect(byTest(w, 'ig-fest-date').text()).toBe('DEC 10');
  });

  it('renders the headline banner', () => {
    const banner = byTest(mountFest({ matchup: matchup() }), 'ig-fest-banner');
    expect(banner.text()).toContain('IFA · On form');
    expect(banner.text()).toContain('Unbeaten in last 5 — 4 wins, 1 draw');
  });

  it('shows table, record and goals', () => {
    const panel = byTest(
      mountFest({ matchup: matchup() }),
      'ig-fest-stats-home'
    );
    expect(panel.text()).toContain('9th');
    expect(panel.text()).toContain('3-1-3');
    expect(panel.text()).toContain('13');
  });

  it('orders the last-5 tiles oldest to newest, outlining the newest', () => {
    const panel = byTest(
      mountFest({ matchup: matchup() }),
      'ig-fest-stats-home'
    );
    const tiles = panel.findAll('[data-testid="ig-fest-tile"]');
    expect(tiles.map(t => t.text())).toEqual(['W', 'W', 'W', 'W', 'D']);
    expect(tiles[4].classes()).toContain('tile--newest');
    expect(tiles[0].classes()).not.toContain('tile--newest');
  });

  it('omits panel parts with no data instead of rendering zeros', () => {
    const m = matchup();
    m.away.dossier = { conferences: [], form: [], error: null };
    m.home.dossier.conferences = [
      conf('Northeast', 'Homegrown', { no_results: true }),
    ];
    const w = mountFest({ matchup: m });

    // Away has nothing at all: no panel.
    expect(byTest(w, 'ig-fest-stats-away').exists()).toBe(false);
    // Home has form only: tiles, but no table/record/goals cells.
    const home = byTest(w, 'ig-fest-stats-home');
    expect(home.findAll('[data-testid="ig-fest-tile"]')).toHaveLength(5);
    expect(home.find('.stat-cells').exists()).toBe(false);
    expect(home.text()).not.toMatch(/\b0\b/);
  });

  it('falls back to initials when a club has no crest', () => {
    const w = mountFest({
      match: festMatch({ home_team_club: { logo_url: null } }),
    });
    expect(w.find('.crest-initials').exists()).toBe(true);
  });

  it('keeps the Fest footer; only the Match of the Day card links to Ranking (SB-1933)', () => {
    const text = mountFest().text();
    expect(text).toContain('TRACK EVERY FEST SCORE');
    expect(text).toContain('MISSINGTABLE.COM');
    expect(text).not.toContain('MISSINGTABLE.COM/RANKING');
    expect(text).not.toContain('CROSS-CONFERENCE LEADERS');
  });

  it('still renders in result mode', () => {
    const w = mountFest({ mode: 'result' });
    expect(w.find('[data-template="fest"]').exists()).toBe(true);
  });
});
