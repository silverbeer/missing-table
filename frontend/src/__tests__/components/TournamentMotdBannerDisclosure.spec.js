/**
 * TournamentMotdBanner — the closed strip (SB-1935).
 *
 * Like the Match of the Week strip (SB-1010): one line, closed until asked,
 * each banner opening on its own.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import TournamentMotdBanner from '@/components/TournamentMotdBanner.vue';

const match = (over = {}) => ({
  id: 501,
  home_team: { id: 1, name: 'IFA' },
  away_team: { id: 2, name: 'Cedar Stars' },
  age_group: { id: 3, name: 'U15' },
  home_score: null,
  away_score: null,
  match_status: 'scheduled',
  ...over,
});

const pick = (over = {}) => ({
  match_date: '2026-12-03',
  blurb: 'Group decider',
  reasons: [{ text: 'Both unbeaten' }],
  match: match(),
  ...over,
});

const toggle = w => w.find('[data-testid="motd-disclosure"]');
const panel = w => w.find('[data-testid="motd-panel"]');
const teaser = w => w.find('[data-testid="motd-teaser"]').text();

describe('TournamentMotdBanner — closed by default', () => {
  it('renders only the strip until opened', () => {
    const w = mount(TournamentMotdBanner, {
      props: { pick: pick(), dayLabel: 'Tomorrow' },
    });
    expect(panel(w).exists()).toBe(false);
    expect(w.find('[data-testid="motd-fixture"]').exists()).toBe(false);
    expect(w.find('[data-testid="motd-reasons"]').exists()).toBe(false);
    expect(w.text()).not.toContain('Cedar Stars');
    expect(w.text()).not.toContain('Group decider');
    // The strip still says whose pick it is, and for which day.
    expect(toggle(w).text()).toContain('Match of the Day');
    expect(w.find('[data-testid="motd-age"]').text()).toBe('U15');
    expect(w.find('[data-testid="motd-day"]').text()).toContain('Tomorrow');
    expect(toggle(w).attributes('aria-expanded')).toBe('false');
  });

  it('teases the stage when the pick has one', () => {
    const w = mount(TournamentMotdBanner, {
      props: {
        pick: pick({
          stage: 'pro_player_pathway',
          stage_label: 'Pro Player Pathway',
        }),
      },
    });
    expect(teaser(w)).toBe('See the Pro Player Pathway MOTD');
    expect(w.find('[data-testid="motd-stage"]').text()).toBe(
      'Pro Player Pathway'
    );
  });

  it('teases plainly without a stage', () => {
    const w = mount(TournamentMotdBanner, { props: { pick: pick() } });
    expect(teaser(w)).toBe('See the MOTD');
    expect(w.find('[data-testid="motd-stage"]').exists()).toBe(false);
  });

  it('says when the match is being played, or has been', () => {
    const live = mount(TournamentMotdBanner, {
      props: { pick: pick(), liveMatch: match({ match_status: 'live' }) },
    });
    expect(teaser(live)).toBe('Being played right now — see it');

    const final = mount(TournamentMotdBanner, {
      props: {
        pick: pick({
          match: match({
            match_status: 'completed',
            home_score: 2,
            away_score: 1,
          }),
        }),
      },
    });
    expect(teaser(final)).toBe('Played — see the result');
    expect(final.find('[data-testid="motd-score"]').exists()).toBe(false);
  });
});

describe('TournamentMotdBanner — toggling', () => {
  it('opens and closes on click, with aria-expanded and aria-controls', async () => {
    const w = mount(TournamentMotdBanner, { props: { pick: pick() } });
    const id = toggle(w).attributes('aria-controls');
    expect(id).toBeTruthy();

    await toggle(w).trigger('click');
    expect(toggle(w).attributes('aria-expanded')).toBe('true');
    expect(panel(w).exists()).toBe(true);
    expect(panel(w).attributes('id')).toBe(id);
    expect(w.find('.motd-chevron').classes()).toContain('motd-chevron--open');
    expect(panel(w).text()).toContain('Cedar Stars');
    expect(panel(w).text()).toContain('Group decider');
    expect(w.findAll('[data-testid="motd-reason"]')).toHaveLength(1);

    await toggle(w).trigger('click');
    expect(toggle(w).attributes('aria-expanded')).toBe('false');
    expect(panel(w).exists()).toBe(false);
  });

  it('is a native button, so Enter and Space toggle it too', () => {
    const w = mount(TournamentMotdBanner, { props: { pick: pick() } });
    expect(toggle(w).element.tagName).toBe('BUTTON');
    expect(toggle(w).attributes('type')).toBe('button');
  });

  it('does not emit select-match when only the strip is toggled', async () => {
    const w = mount(TournamentMotdBanner, { props: { pick: pick() } });
    await toggle(w).trigger('click');
    expect(w.emitted('select-match')).toBeUndefined();
  });

  it('opens each banner on its own, with its own panel id', async () => {
    const Two = {
      components: { TournamentMotdBanner },
      props: ['a', 'b'],
      template:
        '<div><TournamentMotdBanner :pick="a" /><TournamentMotdBanner :pick="b" /></div>',
    };
    const w = mount(Two, {
      props: {
        a: pick({ stage_label: 'AD Cup' }),
        b: pick({
          stage_label: 'Fest - Showcase',
          match: match({ id: 502, home_team: { id: 9, name: 'Bolts' } }),
        }),
      },
    });
    const toggles = w.findAll('[data-testid="motd-disclosure"]');
    expect(toggles).toHaveLength(2);
    const ids = toggles.map(t => t.attributes('aria-controls'));
    expect(new Set(ids).size).toBe(2);

    await toggles[1].trigger('click');
    expect(toggles[0].attributes('aria-expanded')).toBe('false');
    expect(toggles[1].attributes('aria-expanded')).toBe('true');
    const panels = w.findAll('[data-testid="motd-panel"]');
    expect(panels).toHaveLength(1);
    expect(panels[0].attributes('id')).toBe(ids[1]);
    expect(panels[0].text()).toContain('Bolts');

    await toggles[0].trigger('click');
    expect(w.findAll('[data-testid="motd-panel"]')).toHaveLength(2);
    await toggles[1].trigger('click');
    expect(toggles[0].attributes('aria-expanded')).toBe('true');
    expect(toggles[1].attributes('aria-expanded')).toBe('false');
  });
});

// happy-dom applies no SFC styles, so the one-line rule is read off the
// component's own stylesheet, as IgShareModal.theme.spec.js does.
describe('TournamentMotdBanner — one line on a phone', () => {
  const source = readFileSync(
    resolve(
      dirname(fileURLToPath(import.meta.url)),
      '../../components/TournamentMotdBanner.vue'
    ),
    'utf8'
  );
  const css = source.split('<style scoped>')[1] ?? '';
  const rule = selector => {
    const at = css.indexOf(`${selector} {`);
    expect(at, selector).toBeGreaterThan(-1);
    return css.slice(at, css.indexOf('}', at));
  };

  it('never wraps the strip, and truncates the teaser with an ellipsis', () => {
    expect(rule('.motd-toggle')).toContain('white-space: nowrap');
    const teaserRule = rule('.motd-teaser,\n.motd-teaser-short');
    expect(teaserRule).toContain('white-space: nowrap');
    expect(teaserRule).toContain('text-overflow: ellipsis');
    expect(teaserRule).toContain('overflow: hidden');
    expect(teaserRule).toContain('min-width: 0');
  });

  it('drops the age group and the day first on narrow screens', () => {
    const narrow = css.slice(css.indexOf('@media (max-width: 400px)'));
    expect(narrow).toMatch(
      /\.motd-age,\s*\.motd-day,\s*\.motd-eyebrow-long,\s*\.motd-teaser\s*\{\s*display: none;/
    );
  });
});
