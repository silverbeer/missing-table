/**
 * AdminTeams.vue — team name / parent-club search/filter.
 *
 * Mocks the auth store's apiRequest (dispatching per URL — teams list plus the
 * reference-data fetches on mount) and asserts the client-side filter narrows
 * the rendered team rows and surfaces a no-results row.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import AdminTeams from '@/components/admin/AdminTeams.vue';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));

const TEAMS = [
  {
    id: 1,
    name: 'ALBION SC Colorado',
    parent_club: { name: 'ALBION SC Colorado' },
    league_name: 'Homegrown',
    age_groups: [],
  },
  {
    id: 2,
    name: 'AC River',
    parent_club: { name: 'AC River' },
    league_name: 'Homegrown',
    age_groups: [],
  },
  {
    id: 3,
    name: 'PDA Tigers',
    parent_club: { name: 'Players Development Academy' },
    league_name: 'Homegrown',
    age_groups: [],
  },
];

// Per-test participation rows returned by GET /api/teams/{id}/match-types.
let participationRows = [];
let teamRows = TEAMS;

// On mount AdminTeams loads teams + age-groups/clubs/divisions/leagues/match-types/seasons.
const byUrl = (url, opts) => {
  const method = (opts && opts.method) || 'GET';
  // GET /api/teams/{id}/match-types → current per-age participation.
  if (url.endsWith('/api/match-types'))
    return Promise.resolve([{ id: 3, name: 'Friendly' }]);
  if (url.endsWith('/match-types') && method === 'GET') {
    return Promise.resolve(participationRows);
  }
  if (url.includes('/api/teams'))
    return Promise.resolve(teamRows.map(t => ({ ...t })));
  return Promise.resolve([]);
};

const mountTeams = (teams = TEAMS) => {
  teamRows = teams;
  participationRows = [];
  mockAuthStore = {
    userRole: { value: 'admin' },
    userClubId: { value: null },
    apiRequest: vi.fn((url, opts) => byUrl(url, opts)),
  };
  return mount(AdminTeams, { global: { stubs: { teleport: true } } });
};

describe('AdminTeams search', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders all teams before searching', async () => {
    const wrapper = mountTeams();
    await flushPromises();
    expect(wrapper.findAll('[data-team-row]')).toHaveLength(3);
  });

  it('filters by team name', async () => {
    const wrapper = mountTeams();
    await flushPromises();

    await wrapper.find('[data-testid="team-search"]').setValue('albion');

    const rows = wrapper.findAll('[data-team-row]');
    expect(rows).toHaveLength(1);
    expect(rows[0].text()).toContain('ALBION SC Colorado');
  });

  it('also matches on parent club name', async () => {
    const wrapper = mountTeams();
    await flushPromises();

    // "PDA Tigers" team belongs to the "Players Development Academy" club.
    await wrapper
      .find('[data-testid="team-search"]')
      .setValue('players development');

    const rows = wrapper.findAll('[data-team-row]');
    expect(rows).toHaveLength(1);
    expect(rows[0].text()).toContain('PDA Tigers');
  });

  it('shows a no-results row when nothing matches', async () => {
    const wrapper = mountTeams();
    await flushPromises();

    await wrapper.find('[data-testid="team-search"]').setValue('zzzzz');

    expect(wrapper.find('[data-testid="team-search-empty"]').exists()).toBe(
      true
    );
    expect(wrapper.findAll('[data-team-row]')).toHaveLength(0);
  });
});

// Per-age-group match-type participation matrix (SB-362). Each cell is one
// (match_type, age_group) pair, editable independently. Regression guards:
// (1) the correct /match-types route + match_type_id field (never /game-types),
// (2) toggling one age group must not touch the others.
describe('AdminTeams match-type participation matrix', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  const callsMatching = pred =>
    mockAuthStore.apiRequest.mock.calls.filter(([url]) => pred(url));

  const TEAM = {
    id: 3,
    name: 'IFA',
    club_id: null,
    academy_team: false,
    age_groups: [
      { id: 10, name: 'U15' },
      { id: 11, name: 'U14' },
    ],
  };

  // U15 = id 10, U14 = id 11. Friendly = 3.
  const openEditor = async rows => {
    const wrapper = mountTeams([TEAM]);
    await flushPromises();
    participationRows = rows;
    await wrapper.find('[data-testid="edit-team-button"]').trigger('click');
    await flushPromises();
    mockAuthStore.apiRequest.mockClear();
    return wrapper;
  };
  const box = (wrapper, key) =>
    wrapper.find(`[data-participation-cell="${key}"]`);
  const submit = async wrapper => {
    await wrapper.find('form').trigger('submit');
    await flushPromises();
  };

  it('loads current participation into the matrix on edit', async () => {
    const wrapper = await openEditor([{ match_type_id: 3, age_group_id: 11 }]);
    expect(box(wrapper, '3:11').element.checked).toBe(true); // U14 on
    expect(box(wrapper, '3:10').element.checked).toBe(false); // U15 off
  });

  it('adds Friendly for U15 only, via POST /match-types with match_type_id', async () => {
    const wrapper = await openEditor([{ match_type_id: 3, age_group_id: 11 }]);
    await box(wrapper, '3:10').setValue(true);
    await submit(wrapper);

    // Never hits the old non-existent route.
    expect(callsMatching(u => u.includes('/game-types'))).toHaveLength(0);
    const changes = callsMatching(u => u.includes('/match-types'));
    expect(changes).toHaveLength(1);
    expect(changes[0][0]).toMatch(/\/api\/teams\/3\/match-types$/);
    expect(changes[0][1].method).toBe('POST');
    expect(JSON.parse(changes[0][1].body)).toEqual({
      match_type_id: 3,
      age_group_id: 10,
    });
  });

  it('removes Friendly from one age group via DELETE /match-types/{mt}/{ag}', async () => {
    const wrapper = await openEditor([
      { match_type_id: 3, age_group_id: 10 },
      { match_type_id: 3, age_group_id: 11 },
    ]);
    await box(wrapper, '3:10').setValue(false);
    await submit(wrapper);

    // U14 untouched: one call, for age group 10.
    const changes = callsMatching(u => u.includes('/match-types'));
    expect(changes).toHaveLength(1);
    expect(changes[0][0]).toBe(
      'http://localhost:8000/api/teams/3/match-types/3/10'
    );
    expect(changes[0][1].method).toBe('DELETE');
  });

  it('makes no participation calls when nothing changed', async () => {
    const wrapper = await openEditor([{ match_type_id: 3, age_group_id: 10 }]);
    await submit(wrapper);
    expect(callsMatching(u => u.endsWith('/api/teams/3'))).toHaveLength(1);
    expect(callsMatching(u => u.includes('/match-types'))).toHaveLength(0);
  });

  it('keeps the dialog open and says so when a change is refused', async () => {
    const wrapper = await openEditor([]);
    mockAuthStore.apiRequest.mockImplementation((url, opts) =>
      opts?.method === 'POST'
        ? Promise.reject(new Error('no'))
        : byUrl(url, opts)
    );
    await box(wrapper, '3:10').setValue(true);
    await submit(wrapper);
    expect(wrapper.find('[data-testid="record-error"]').text()).toContain(
      'some match-type changes failed'
    );
  });

  it('says so when what the team plays in cannot be loaded, and changes nothing', async () => {
    const wrapper = mountTeams([TEAM]);
    await flushPromises();
    mockAuthStore.apiRequest.mockImplementation((url, opts) =>
      url.endsWith('/match-types')
        ? Promise.reject(new Error('down'))
        : byUrl(url, opts)
    );
    await wrapper.find('[data-testid="edit-team-button"]').trigger('click');
    await flushPromises();
    expect(wrapper.text()).toContain("Couldn't load what this team plays in");
    expect(wrapper.findAll('[data-participation-row]')).toHaveLength(0);

    mockAuthStore.apiRequest.mockClear();
    await submit(wrapper);
    expect(callsMatching(u => u.includes('/match-types'))).toHaveLength(0);
  });
});
