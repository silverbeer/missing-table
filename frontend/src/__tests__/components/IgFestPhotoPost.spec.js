/**
 * Fest Photo (9:16 Story) and Fest Post (square) share cards (SB-1893).
 * Mounted through IgShareCard so the template dispatch is covered.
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
    home_score: 3,
    away_score: 1,
    age_group_name: 'U15',
    tournament_name: '2026 MLS NEXT Fest',
    tournament_group: 'Showcase · Group 17',
    tournament_location: 'Mesa, Arizona',
    location: 'Arizona Athletic Grounds - Field 20',
    scheduled_kickoff: '2026-12-11T03:00:00Z',
    match_date: '2026-12-10',
    ...overrides,
  });

const mountCard = (template, props = {}) =>
  mount(IgShareCard, {
    props: { match: festMatch(), mode: 'preview', template, ...props },
  });

const byTest = (w, id) => w.find(`[data-testid="${id}"]`);

const source = file => {
  const here = dirname(fileURLToPath(import.meta.url));
  return readFileSync(resolve(here, `../../components/ig/${file}`), 'utf8');
};

describe.each([
  ['fest-photo', 'IgFestPhoto.vue', 1920],
  ['fest-post', 'IgFestPost.vue', 1080],
])('%s', (template, file, height) => {
  it(`renders a 1080×${height} root`, () => {
    expect(
      mountCard(template).find(`[data-template="${template}"]`).exists()
    ).toBe(true);
    // jsdom does not apply <style scoped>, so read the size off the source.
    expect(source(file)).toMatch(
      new RegExp(
        `\\.ig-share-card\\s*\\{[^}]*width:\\s*1080px;[^}]*height:\\s*${height}px;`
      )
    );
  });

  it('a preview shows VS, kickoff in Mesa and the venue, no score', () => {
    const w = mountCard(template);
    expect(byTest(w, 'ig-fest-score').exists()).toBe(false);
    expect(byTest(w, 'ig-fest-eyebrow').text()).toBe('Matchday');
    expect(byTest(w, 'ig-fest-date').text()).toBe('THU DEC 10 · 8:00PM');
    expect(byTest(w, 'ig-fest-venue').text()).toBe(
      'Showcase G17 · Arizona Athletic Grounds · Field 20'
    );
    expect(byTest(w, 'ig-fest-age').text()).toBe('U15');
  });

  it('a result shows the final score and no kickoff', () => {
    const w = mountCard(template, { mode: 'result' });
    expect(byTest(w, 'ig-fest-eyebrow').text()).toBe('Full time');
    expect(byTest(w, 'ig-fest-score').text().replace(/\s+/g, '')).toBe('3–1');
    expect(byTest(w, 'ig-fest-date').exists()).toBe(false);
  });

  it('uses the photo when there is one', () => {
    const w = mountCard(template, { photoSrc: 'blob:photo' });
    expect(byTest(w, 'ig-photo').attributes('style')).toContain('blob:photo');
  });

  it('names both teams', () => {
    const w = mountCard(template);
    expect(byTest(w, 'ig-home-name').text()).toBe('IFA');
    expect(byTest(w, 'ig-away-name').text()).toBe('AC River');
  });
});

describe('fest-photo without a photo', () => {
  it('falls back to the dusk sky rather than a broken card', () => {
    const w = mountCard('fest-photo');
    expect(byTest(w, 'ig-photo').exists()).toBe(false);
    expect(byTest(w, 'ig-fest-photo-fallback').exists()).toBe(true);
  });
});

describe('fest-post without a photo', () => {
  it('shows the desert sun', () => {
    const w = mountCard('fest-post');
    expect(byTest(w, 'ig-photo').exists()).toBe(false);
    expect(byTest(w, 'ig-fest-sun').exists()).toBe(true);
  });
});
