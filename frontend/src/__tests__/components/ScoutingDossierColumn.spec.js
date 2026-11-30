/**
 * ScoutingDossierColumn.vue — the "Last 5" strip (SB-1869).
 *
 * The bug this guards: the dossier API sends `form` newest first, and the
 * strip rendered it as sent, so the latest result sat on the LEFT — the
 * opposite of the league table's Form column. IFA read "D W W W W" with the
 * D being the most recent match, and looked backwards.
 */

import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import ScoutingDossierColumn from '@/components/match/ScoutingDossierColumn.vue';
import ScoutingFormStrip from '@/components/match/ScoutingFormStrip.vue';

const entry = (id, result, date, opponent, score) => ({
  match_id: id,
  date,
  opponent: { id: 100 + id, name: opponent },
  score,
  result,
});

/** As the API sends it: newest first. The D (Nov 21) is the latest match. */
const newestFirst = [
  entry(5, 'D', '2026-11-21', 'AC River', '1-1'),
  entry(4, 'W', '2026-11-15', 'FC Delco', '3-1'),
  entry(3, 'W', '2026-11-08', 'NEFC', '2-0'),
  entry(2, 'W', '2026-11-01', 'Seacoast United', '4-2'),
  entry(1, 'W', '2026-10-25', 'Boston Bolts', '1-0'),
];

const side = (form = newestFirst) => ({
  dossier: {
    team: { id: 19, name: 'IFA', club_name: 'IFA', logo_url: null },
    age_group: { id: 15, name: 'U15' },
    context: null,
    conferences: [],
    totals: null,
    key_wins: [],
    form,
    flags: [],
    error: null,
  },
  badges: [],
  badges_note: null,
});

const mountColumn = s =>
  mount(ScoutingDossierColumn, {
    props: { side: s, teamName: 'IFA' },
    global: { stubs: { ClubLogo: true } },
  });

// The strip moved into the head-to-head rows (SB-1906); same component rules.
const mountStrip = s =>
  mount(ScoutingFormStrip, { props: { form: s.dossier.form } });

describe('ScoutingFormStrip — the Last 5 strip (SB-1869)', () => {
  it('renders oldest to newest, latest result on the right', () => {
    const wrapper = mountStrip(side());
    const chips = wrapper
      .findAll('[data-testid="scouting-form-result"]')
      .map(c => c.text());
    expect(chips).toEqual(['W', 'W', 'W', 'W', 'D']);
  });

  it('labels the strip with its reading direction', () => {
    const strip = mountStrip(side()).find('[data-testid="scouting-form"]');
    expect(strip.attributes('aria-label')).toBe(
      'Last 5 results, oldest to newest: Win, Win, Win, Win, Draw'
    );
  });

  it('titles each chip with result, score, opponent and date', () => {
    const chips = mountStrip(side()).findAll(
      '[data-testid="scouting-form-result"]'
    );
    expect(chips[0].attributes('title')).toBe('Win 1-0 v Boston Bolts, Oct 25');
    expect(chips[4].attributes('title')).toBe('Draw 1-1 v AC River, Nov 21');
  });

  it('does not reorder the API data it was given', () => {
    const s = side();
    mountStrip(s);
    expect(s.dossier.form.map(f => f.result)).toEqual([
      'D',
      'W',
      'W',
      'W',
      'W',
    ]);
  });

  it('shows no strip when the team has no results', () => {
    const wrapper = mountStrip(side([]));
    expect(wrapper.find('[data-testid="scouting-form"]').exists()).toBe(false);
  });
});

describe('ScoutingDossierColumn — a pro academy a year up (SB-1900)', () => {
  const academy = () => {
    const s = side();
    s.dossier.flags = ['league_age_up'];
    s.dossier.age_group = { id: 16, name: 'U16' };
    s.dossier.context = {
      match_id: 9,
      bracket_age_group: { id: 15, name: 'U15' },
      season_age_group: { id: 16, name: 'U16' },
      league_age_up: true,
    };
    return s;
  };

  it('says the league is at U16, not "Older age group"', () => {
    const labels = mountColumn(academy())
      .findAll('[data-testid="scouting-label"]')
      .map(l => l.text());
    expect(labels).toEqual(['Pro academy · league at U16']);
  });
});
