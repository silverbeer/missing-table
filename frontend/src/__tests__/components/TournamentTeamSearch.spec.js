/**
 * TournamentTeamSearch.vue — the club / team typeahead on a large
 * tournament (SB-1870).
 *
 * The server is asked only after typing pauses, and never for fewer than two
 * characters. Results are an ARIA combobox: arrows move, Enter picks, Escape
 * closes. An empty answer says so in words.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ apiRequest }),
}));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://test.example',
}));

import TournamentTeamSearch from '@/components/TournamentTeamSearch.vue';

const IFA = {
  team_id: 88,
  name: 'IFA',
  club_id: 7,
  club_name: 'Intercontinental FA',
  logo_url: null,
  age_groups: [{ id: 3, name: 'U15' }],
  league: 'Homegrown',
};
const IFA_AD = {
  team_id: 89,
  name: 'IFA Academy',
  club_id: 7,
  club_name: 'Intercontinental FA',
  logo_url: null,
  age_groups: [
    { id: 3, name: 'U15' },
    { id: 4, name: 'U16' },
  ],
  league: 'Academy',
};
const UNPLACED = { ...IFA, team_id: 90, name: 'IFA Elite', league: null };

const teamCalls = () =>
  apiRequest.mock.calls
    .map(([url]) => new URL(url))
    .filter(u => u.pathname.endsWith('/teams'));

let wrapper = null;
const mountSearch = () => {
  wrapper = mount(TournamentTeamSearch, {
    props: { tournamentId: 9 },
    attachTo: document.body,
  });
  return wrapper;
};
const input = w => w.find('[data-testid="team-search-input"]');

// Resolve once Date.now() has moved past the millisecond it is called in.
const nextMillisecond = () => {
  const start = Date.now();
  return new Promise(resolve => {
    const tick = () => (Date.now() > start ? resolve() : setTimeout(tick, 0));
    tick();
  });
};

async function typeAndWait(w, text) {
  await input(w).trigger('focus');
  await input(w).setValue(text);
  vi.advanceTimersByTime(250);
  await flushPromises();
}

beforeEach(() => {
  vi.useFakeTimers();
  apiRequest.mockReset();
  apiRequest.mockResolvedValue([IFA, IFA_AD, UNPLACED]);
  vi.spyOn(console, 'error').mockImplementation(() => {});
});
afterEach(() => {
  if (wrapper) wrapper.unmount();
  wrapper = null;
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('TournamentTeamSearch — asking the server', () => {
  it('waits for typing to pause, then asks once with the last text', async () => {
    const w = mountSearch();
    await input(w).trigger('focus');
    await input(w).setValue('if');
    vi.advanceTimersByTime(100);
    await input(w).setValue('ifa');
    vi.advanceTimersByTime(249);
    expect(teamCalls()).toHaveLength(0);
    vi.advanceTimersByTime(1);
    await flushPromises();
    expect(teamCalls()).toHaveLength(1);
    const u = teamCalls()[0];
    expect(u.pathname).toBe('/api/tournaments/9/teams');
    expect(u.searchParams.get('q')).toBe('ifa');
    expect(u.searchParams.get('limit')).toBe('20');
  });

  it('never asks for fewer than two characters', async () => {
    const w = mountSearch();
    await typeAndWait(w, 'i');
    await typeAndWait(w, '  ');
    expect(teamCalls()).toHaveLength(0);
    expect(w.find('[data-testid="team-search-dropdown"]').exists()).toBe(false);
  });

  it('drops an answer for text that has since changed', async () => {
    let resolveFirst;
    apiRequest.mockImplementationOnce(
      () => new Promise(r => (resolveFirst = r))
    );
    const w = mountSearch();
    await typeAndWait(w, 'ifa');
    await typeAndWait(w, 'ifa ac');
    resolveFirst([UNPLACED]);
    await flushPromises();
    const names = w
      .findAll('[data-testid="team-search-option"]')
      .map(o => o.attributes('data-team-id'));
    expect(names).toEqual(['88', '89', '90']);
  });
});

describe('TournamentTeamSearch — results', () => {
  it('shows name, club, age chips and the HG / AD badge', async () => {
    const w = mountSearch();
    await typeAndWait(w, 'ifa');
    const options = w.findAll('[data-testid="team-search-option"]');
    expect(options).toHaveLength(3);
    expect(options[0].text()).toContain('IFA');
    expect(options[0].text()).toContain('Intercontinental FA');
    expect(options[0].text()).toContain('U15');
    expect(options[0].find('[data-testid="team-search-league"]').text()).toBe(
      'HG'
    );
    expect(options[1].find('[data-testid="team-search-league"]').text()).toBe(
      'AD'
    );
    expect(options[1].text()).toContain('U16');
    // No league known: no badge, never a guess.
    expect(options[2].find('[data-testid="team-search-league"]').exists()).toBe(
      false
    );
  });

  it('says so in words when nothing matches', async () => {
    apiRequest.mockResolvedValue([]);
    const w = mountSearch();
    await typeAndWait(w, 'xyz');
    expect(w.find('[data-testid="team-search-status"]').text()).toBe(
      "No teams match 'xyz'"
    );
    expect(w.findAll('[data-testid="team-search-option"]')).toHaveLength(0);
    expect(input(w).attributes('aria-expanded')).toBe('false');
  });

  it('says the search is unavailable when the request fails', async () => {
    apiRequest.mockRejectedValue(new Error('boom'));
    const w = mountSearch();
    await typeAndWait(w, 'ifa');
    expect(w.find('[data-testid="team-search-status"]').text()).toContain(
      "isn't available"
    );
  });
});

describe('TournamentTeamSearch — combobox keyboard', () => {
  it('wires the ARIA combobox to its listbox', async () => {
    const w = mountSearch();
    expect(input(w).attributes('role')).toBe('combobox');
    expect(input(w).attributes('aria-expanded')).toBe('false');
    await typeAndWait(w, 'ifa');
    expect(input(w).attributes('aria-expanded')).toBe('true');
    const list = w.find('[role="listbox"]');
    expect(input(w).attributes('aria-controls')).toBe(list.attributes('id'));
    const first = w.findAll('[role="option"]')[0];
    expect(input(w).attributes('aria-activedescendant')).toBe(
      first.attributes('id')
    );
    expect(first.attributes('aria-selected')).toBe('true');
  });

  it('moves with the arrows, wraps, and picks with Enter', async () => {
    const w = mountSearch();
    await typeAndWait(w, 'ifa');
    await input(w).trigger('keydown', { key: 'ArrowDown' });
    await input(w).trigger('keydown', { key: 'ArrowDown' });
    await input(w).trigger('keydown', { key: 'ArrowDown' });
    // Wrapped back to the first, then up to the last.
    await input(w).trigger('keydown', { key: 'ArrowUp' });
    const selected = w.find('[role="option"][aria-selected="true"]');
    expect(selected.attributes('data-team-id')).toBe('90');
    await input(w).trigger('keydown', { key: 'Enter' });
    expect(w.emitted('select')).toEqual([[UNPLACED, null]]);
    // Picked: the field is cleared for the next search.
    expect(input(w).element.value).toBe('');
  });

  it('Escape closes the list without picking', async () => {
    const w = mountSearch();
    await typeAndWait(w, 'ifa');
    await input(w).trigger('keydown', { key: 'Escape' });
    expect(input(w).attributes('aria-expanded')).toBe('false');
    expect(w.emitted('select')).toBeUndefined();
  });

  it('a click picks the team', async () => {
    const w = mountSearch();
    await typeAndWait(w, 'ifa');
    await w.findAll('[data-testid="team-search-option"]')[1].trigger('click');
    expect(w.emitted('select')).toEqual([[IFA_AD, null]]);
  });
});

describe('TournamentTeamSearch — Enter before the answer', () => {
  it('asks for the text on screen, then picks from that answer', async () => {
    const w = mountSearch();
    await typeAndWait(w, 'ifa');
    apiRequest.mockResolvedValue([IFA_AD]);
    // Typed on; Enter lands before the pause is over.
    await input(w).setValue('ifa ac');
    await input(w).trigger('keydown', { key: 'Enter' });
    await flushPromises();
    expect(teamCalls().at(-1).searchParams.get('q')).toBe('ifa ac');
    expect(w.emitted('select')).toEqual([[IFA_AD, null]]);
  });
});

describe('TournamentTeamSearch — league unknown', () => {
  it('shows a muted "?" instead of a badge when the lookup failed', async () => {
    apiRequest.mockResolvedValue([
      { ...UNPLACED, league_known: false },
      UNPLACED,
    ]);
    const w = mountSearch();
    await typeAndWait(w, 'ifa');
    const [unknown, unplaced] = w.findAll('[data-testid="team-search-option"]');
    const mark = unknown.find('[data-testid="team-search-league-unknown"]');
    expect(mark.text()).toBe('?');
    expect(mark.attributes('title')).toBe('Conference unknown');
    expect(unknown.find('[data-testid="team-search-league"]').exists()).toBe(
      false
    );
    // Placed in no conference: neither mark.
    expect(
      unplaced.find('[data-testid="team-search-league-unknown"]').exists()
    ).toBe(false);
    expect(unplaced.find('[data-testid="team-search-league"]').exists()).toBe(
      false
    );
  });
});

describe('TournamentTeamSearch — phone overlay', () => {
  // Open, the panel is teleported to <body>, above the app header.
  const bodyPanel = () =>
    document.body.querySelector('body > [data-testid="team-search-panel"]');
  const bodyInput = () =>
    document.body.querySelector('[data-testid="team-search-input"]');

  it('opens full screen from the search button and closes on Cancel', async () => {
    const w = mountSearch();
    expect(
      w.find('[data-testid="team-search-panel"]').attributes('role')
    ).toBeUndefined();
    expect(bodyPanel()).toBeNull();
    await w.find('[data-testid="team-search-open"]').trigger('click');
    await flushPromises();
    expect(bodyPanel().getAttribute('role')).toBe('dialog');
    expect(document.activeElement).toBe(bodyInput());
    bodyPanel().querySelector('[data-testid="team-search-cancel"]').click();
    await flushPromises();
    expect(bodyPanel()).toBeNull();
    expect(
      w.find('[data-testid="team-search-panel"]').attributes('role')
    ).toBeUndefined();
    expect(document.activeElement).toBe(
      w.find('[data-testid="team-search-open"]').element
    );
  });

  it('searches inside the overlay and closes once a team is picked', async () => {
    const w = mountSearch();
    await w.find('[data-testid="team-search-open"]').trigger('click');
    await flushPromises();
    const el = bodyInput();
    el.value = 'ifa';
    el.dispatchEvent(new Event('input'));
    await flushPromises();
    vi.advanceTimersByTime(250);
    await flushPromises();
    expect(
      bodyPanel().querySelectorAll('[data-testid="team-search-option"]')
    ).toHaveLength(3);
    el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    await flushPromises();
    expect(w.emitted('select')).toEqual([[IFA, null]]);
    expect(bodyPanel()).toBeNull();
  });

  it('Escape closes the overlay', async () => {
    // Vue drops an event stamped at or before the millisecond its listener
    // was attached (runtime-dom's `_vts <= invoker.attached`). The fake clock
    // makes every event look that old, and on a fast machine mount, click and
    // dispatch can share one real millisecond too: then onEscape never runs
    // (SB-2177). A real keypress always comes later, so wait for the clock.
    vi.useRealTimers();
    const w = mountSearch();
    await w.find('[data-testid="team-search-open"]').trigger('click');
    await flushPromises();
    await nextMillisecond();
    bodyInput().dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })
    );
    await flushPromises();
    expect(bodyPanel()).toBeNull();
  });
});
