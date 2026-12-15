/**
 * TournamentMatchCenter.vue — a large tournament read one day at a time,
 * narrowed by conference, with the view in the URL (SB-1865 / SB-1753).
 *
 * Fixtures are scraped matches with no user data. window.location is a plain
 * object in this suite (see setup.js), so history is faked the way
 * TournamentMatchCenterIndex.spec.js does it.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ apiRequest, isAuthenticated: { value: false } }),
}));

import { routerHistory } from '../helpers/routerHistory';
import TournamentMatchCenter from '@/components/TournamentMatchCenter.vue';

const SEASONS = [
  {
    id: 4,
    name: '2026-2027',
    start_date: '2026-08-01',
    end_date: '2027-06-30',
  },
];
const U15 = { id: 3, name: 'U15' };
const U16 = { id: 4, name: 'U16' };
const FEST = {
  id: 9,
  season_id: 4,
  name: 'MLS NEXT Fest',
  start_date: '2026-12-02',
  end_date: '2026-12-04',
  location: 'Mesa, Arizona',
  match_count: 2365,
  age_groups: [U15, U16],
};
const DAYS = [
  { date: '2026-12-02', count: 40 },
  { date: '2026-12-03', count: 38 },
  { date: '2026-12-04', count: 36 },
];
const CONFERENCES = [
  { id: 21, name: 'Northeast', league: 'Homegrown', team_count: 14 },
  { id: 31, name: 'Northeast', league: 'Academy', team_count: 9 },
];

let nextId = 1;
const mkMatch = (date, kickoffUtc, over = {}) => {
  const id = nextId++;
  return {
    id,
    match_date: date,
    scheduled_kickoff: kickoffUtc ? `${date}T${kickoffUtc}:00+00:00` : null,
    match_status: 'scheduled',
    home_score: null,
    away_score: null,
    tournament_group: 'Fest - Showcase',
    tournament_round: 'showcase',
    age_group: U15,
    home_team: { id: id * 2, name: `Home ${id}` },
    away_team: { id: id * 2 + 1, name: `Away ${id}` },
    home_team_club: null,
    away_team_club: null,
    ...over,
  };
};

const parse = url => new URL(url, 'http://test.example');
const query = url => Object.fromEntries(parse(url).searchParams.entries());
const requests = pathEnd =>
  apiRequest.mock.calls
    .map(([url]) => url)
    .filter(url => parse(url).pathname.endsWith(pathEnd));

let wrapper = null;
let history = null;

/**
 * `matchesFor(q)`: every match the server would return for that query.
 * `filters(q)`: the filters response (or an Error to fail).
 */
async function mountAt(
  path,
  {
    matchesFor = () => [],
    filters = () => ({
      facets_available: true,
      age_groups: [
        { id: 3, name: 'U15', matches: 400, matches_on_date: 40 },
        { id: 4, name: 'U16', matches: 380, matches_on_date: 30 },
      ],
      groups: [],
      days: DAYS,
      conferences: CONFERENCES,
      unplaced: { count: 7, total: 120 },
      today: '2026-11-28',
    }),
  } = {}
) {
  apiRequest.mockReset();
  apiRequest.mockImplementation(url => {
    const u = parse(url);
    if (u.pathname.endsWith('/api/seasons')) return Promise.resolve(SEASONS);
    if (u.pathname.endsWith('/motd')) return Promise.resolve({ picks: [] });
    if (u.pathname.endsWith('/filters')) {
      const out = filters(query(url));
      return out instanceof Error ? Promise.reject(out) : Promise.resolve(out);
    }
    if (u.pathname.endsWith('/matches')) {
      const q = query(url);
      const all = matchesFor(q);
      const offset = Number(q.offset);
      const limit = Number(q.limit);
      return Promise.resolve({
        matches: all.slice(offset, offset + limit),
        total: all.length,
        limit,
        offset,
      });
    }
    if (u.pathname.endsWith('/api/tournaments')) {
      return Promise.resolve([FEST]);
    }
    return Promise.reject(new Error(`unexpected ${u.pathname}`));
  });
  history = await routerHistory(path);
  wrapper = mount(TournamentMatchCenter, {
    global: { plugins: [history.router], stubs: { MatchDetailView: true } },
  });
  await flushPromises();
  return wrapper;
}

const selectedChip = w =>
  w.find('[data-testid="day-chip"][aria-pressed="true"]');
const lastMatchesQuery = () => query(requests('/matches').at(-1));

beforeEach(() => {
  nextId = 1;
  vi.spyOn(console, 'error').mockImplementation(() => {});
  // The fixtures' "today" is before the event. Pin the clock there, or the
  // suite fails on any real day the fixture tournament spans (Dec 2026).
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-11-28T17:00:00Z'));
});
afterEach(() => {
  vi.useRealTimers();
  if (wrapper) wrapper.unmount();
  wrapper = null;
  vi.restoreAllMocks();
  delete window.location.pathname;
  window.location.search = '';
  window.localStorage.clear();
});

describe('day strip — which day opens', () => {
  it('opens on the first day when today is not a tournament day', async () => {
    const w = await mountAt('/tournaments/9');
    expect(selectedChip(w).attributes('data-date')).toBe('2026-12-02');
    expect(lastMatchesQuery().on_date).toBe('2026-12-02');
  });

  it('opens on today when today is a tournament day', async () => {
    // Noon in Mesa on Thu 3 Dec. Only Date is faked; promises still flush.
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-12-03T19:00:00Z'));
    const base = await mountAt('/tournaments/9', {
      filters: () => ({
        facets_available: true,
        age_groups: [{ id: 3, name: 'U15', matches: 400, matches_on_date: 38 }],
        groups: [],
        days: DAYS,
        conferences: CONFERENCES,
        unplaced: null,
        today: '2026-12-03',
      }),
    });
    expect(selectedChip(base).attributes('data-date')).toBe('2026-12-03');
    expect(
      base
        .find('[data-testid="day-chip"][data-today="true"]')
        .attributes('data-date')
    ).toBe('2026-12-03');
    // The page was asked for today, never first for another day.
    expect(requests('/matches').map(u => query(u).on_date)).toEqual([
      '2026-12-03',
    ]);
  });

  it('shows no strip and sends no day when the API lists no days', async () => {
    const w = await mountAt('/tournaments/9', {
      filters: () => ({
        facets_available: true,
        age_groups: [{ id: 3, name: 'U15', matches: 400, matches_on_date: 0 }],
        groups: [],
      }),
      matchesFor: () => [mkMatch('2026-12-02', '15:00')],
    });
    expect(w.find('[data-testid="tournament-day-strip"]').exists()).toBe(false);
    expect(lastMatchesQuery().on_date).toBeUndefined();
    expect(w.findAll('[data-testid="tournament-match-row"]')).toHaveLength(1);
  });
});

describe('day strip — moving between days', () => {
  it('next and previous ask for that day, and stop at the ends', async () => {
    const w = await mountAt('/tournaments/9');
    expect(
      w.find('[data-testid="day-prev"]').attributes('disabled')
    ).toBeDefined();

    await w.find('[data-testid="day-next"]').trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().on_date).toBe('2026-12-03');

    await w.find('[data-testid="day-next"]').trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().on_date).toBe('2026-12-04');
    expect(
      w.find('[data-testid="day-next"]').attributes('disabled')
    ).toBeDefined();

    // The filters for the open day are asked for that day too.
    expect(query(requests('/filters').at(-1)).on_date).toBe('2026-12-04');
  });
});

describe('the selected day’s list', () => {
  it('groups the day under kickoff time slots in venue time', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: q =>
        q.on_date === '2026-12-02'
          ? [
              mkMatch('2026-12-02', '17:00'),
              mkMatch('2026-12-02', '15:00'),
              mkMatch('2026-12-02', '15:00'),
              mkMatch('2026-12-02', null),
            ]
          : [],
    });
    const labels = w
      .findAll('[data-testid="tournament-time-slot-label"]')
      .map(s => s.text());
    // Mesa, Arizona: UTC-7, whatever the test machine's zone.
    expect(labels).toEqual(['8:00 AM', '10:00 AM', 'Time TBD']);
    expect(w.find('[data-testid="tournament-zone-note"]').text()).toContain(
      'Mesa, Arizona'
    );
    // Scraped fixtures with no scores: vs, never 0-0.
    expect(w.text()).not.toMatch(/\b0\s*[-–]\s*0\b/);
  });
});

describe('conference filter', () => {
  it('sends conference_id with the open day', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: () => [mkMatch('2026-12-02', '15:00')],
    });
    await w.find('[data-testid="tournament-conference-select"]').setValue('21');
    await flushPromises();
    expect(lastMatchesQuery()).toMatchObject({
      age_group_id: '3',
      on_date: '2026-12-02',
      conference_id: '21',
    });
    expect(w.find('[data-testid="tournament-unplaced-note"]').text()).toContain(
      '7 of 120 teams'
    );
  });

  it('a conference with no matches that day gets words and a way out', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: q =>
        q.conference_id ? [] : [mkMatch('2026-12-02', '15:00')],
    });
    await w.find('[data-testid="tournament-conference-select"]').setValue('21');
    await flushPromises();

    expect(w.find('[data-testid="tournament-page-empty"]').text()).toBe(
      'No U15 Northeast (Homegrown) matches on Wednesday, December 2.'
    );
    expect(w.find('[data-testid="tournament-page-loading"]').exists()).toBe(
      false
    );

    await w
      .find('[data-testid="tournament-empty-all-conferences"]')
      .trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().conference_id).toBeUndefined();
    expect(w.findAll('[data-testid="tournament-match-row"]')).toHaveLength(1);
  });
});

describe('the view in the URL', () => {
  it('writes the opened view into the address bar without a new entry', async () => {
    await mountAt('/tournaments/9');
    expect(history.path()).toBe('/tournaments/9?day=2026-12-02&age=3');
    expect(history.push).not.toHaveBeenCalled();
  });

  it('a link opens the same view', async () => {
    const w = await mountAt('/tournaments/9?day=2026-12-03&age=4&conf=31');
    expect(selectedChip(w).attributes('data-date')).toBe('2026-12-03');
    expect(w.vm.viewedAgeGroupId).toBe(4);
    expect(requests('/matches').map(query)[0]).toMatchObject({
      age_group_id: '4',
      on_date: '2026-12-03',
      conference_id: '31',
    });
    expect(history.path()).toBe('/tournaments/9?day=2026-12-03&age=4&conf=31');
  });

  it('a link to a day or conference the tournament does not have falls back', async () => {
    await mountAt('/tournaments/9?day=2027-01-01&conf=999');
    expect(history.path()).toBe('/tournaments/9?day=2026-12-02&age=3');
    expect(lastMatchesQuery().conference_id).toBeUndefined();
  });

  it('each change is a history entry, and back / forward restore it', async () => {
    const w = await mountAt('/tournaments/9');
    await w.find('[data-testid="day-next"]').trigger('click');
    await flushPromises();
    await w.find('[data-testid="tournament-conference-select"]').setValue('21');
    await flushPromises();
    expect(history.entries()).toEqual([
      '/tournaments/9?day=2026-12-02&age=3',
      '/tournaments/9?day=2026-12-03&age=3',
      '/tournaments/9?day=2026-12-03&age=3&conf=21',
    ]);

    history.back();
    await flushPromises();
    expect(w.vm.selectedConferenceId).toBe(null);
    expect(lastMatchesQuery().conference_id).toBeUndefined();

    history.back();
    await flushPromises();
    expect(selectedChip(w).attributes('data-date')).toBe('2026-12-02');
    expect(lastMatchesQuery().on_date).toBe('2026-12-02');

    history.forward();
    await flushPromises();
    expect(selectedChip(w).attributes('data-date')).toBe('2026-12-03');
  });
});

describe('the last view is remembered (SB-1905)', () => {
  const MEMORY_KEY = 'mt.filters.v1.tournament.anon';
  const remembered = () =>
    JSON.parse(window.localStorage.getItem(MEMORY_KEY) || 'null');

  it('a filter change is remembered, with the tournament and without the day', async () => {
    const w = await mountAt('/tournaments/9');
    expect(remembered()).toBe(null); // opening a page is not a choice
    await w.find('[data-testid="day-next"]').trigger('click');
    await flushPromises();
    await w.find('[data-testid="tournament-conference-select"]').setValue('21');
    await flushPromises();
    expect(remembered()).toMatchObject({
      v: 1,
      tournamentId: 9,
      ageGroupId: 3,
      conferenceId: 21,
      teamId: null,
    });
    expect(remembered()).not.toHaveProperty('day');
  });

  it('coming back with no view in the link opens the remembered one, on the default day', async () => {
    const first = await mountAt('/tournaments/9');
    await first
      .find('[data-testid="tournament-conference-select"]')
      .setValue('31');
    await flushPromises();
    first.unmount();
    wrapper = null;

    await mountAt('/tournaments/9');
    expect(history.path()).toBe('/tournaments/9?day=2026-12-02&age=3&conf=31');
    expect(lastMatchesQuery()).toMatchObject({
      on_date: '2026-12-02',
      conference_id: '31',
    });
  });

  it('a link that names a view wins over the memory', async () => {
    window.localStorage.setItem(
      MEMORY_KEY,
      JSON.stringify({ v: 1, tournamentId: 9, ageGroupId: 3, conferenceId: 21 })
    );
    await mountAt('/tournaments/9?day=2026-12-03&age=4');
    expect(history.path()).toBe('/tournaments/9?day=2026-12-03&age=4');
    expect(lastMatchesQuery().conference_id).toBeUndefined();
  });

  it('memory of another tournament is not applied', async () => {
    window.localStorage.setItem(
      MEMORY_KEY,
      JSON.stringify({ v: 1, tournamentId: 8, ageGroupId: 4, conferenceId: 31 })
    );
    await mountAt('/tournaments/9');
    expect(history.path()).toBe('/tournaments/9?day=2026-12-02&age=3');
  });

  it('a remembered conference the tournament no longer has falls back', async () => {
    window.localStorage.setItem(
      MEMORY_KEY,
      JSON.stringify({
        v: 1,
        tournamentId: 9,
        ageGroupId: 4,
        conferenceId: 999,
      })
    );
    await mountAt('/tournaments/9');
    expect(history.path()).toBe('/tournaments/9?day=2026-12-02&age=4');
    expect(lastMatchesQuery().conference_id).toBeUndefined();
  });
});

describe('a tag shared by a whole time slot', () => {
  it('is said once on the slot header, and per card when the slot is mixed', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: () => [
        mkMatch('2026-12-02', '15:00'),
        mkMatch('2026-12-02', '15:00'),
        mkMatch('2026-12-02', '17:00'),
        mkMatch('2026-12-02', '17:00', { tournament_group: 'HD · A' }),
      ],
    });
    const slots = w.findAll('[data-testid="tournament-time-slot"]');
    const shared = slots[0].find('[data-testid="tournament-time-slot-group"]');
    expect(shared.text()).toBe('Fest - Showcase');
    expect(slots[0].findAll('[data-variant="group"]')).toHaveLength(1);

    expect(
      slots[1].find('[data-testid="tournament-time-slot-group"]').exists()
    ).toBe(false);
    expect(
      slots[1].findAll('[data-variant="group"]').map(c => c.text())
    ).toEqual(['Fest - Showcase', 'HD · A']);
  });
});

describe('review fixes (SB-1865)', () => {
  const ages = [{ id: 3, name: 'U15', matches: 400, matches_on_date: 0 }];

  it('refetches the filters when the age group does not play the guessed day', async () => {
    // Every age plays from Dec 2; U15 only from Dec 3. Conferences are
    // counted for the day asked: none of U15's teams play on Dec 2.
    const w = await mountAt('/tournaments/9', {
      filters: q => ({
        facets_available: true,
        age_groups: ages,
        groups: [],
        days: q.age_group_id ? DAYS.slice(1) : DAYS,
        conferences: CONFERENCES.map(c => ({
          ...c,
          team_count: q.on_date === '2026-12-03' ? 14 : 0,
        })),
        unplaced: { count: 3, total: 50 },
        today: '2026-11-28',
      }),
      matchesFor: () => [mkMatch('2026-12-03', '15:00')],
    });
    expect(selectedChip(w).attributes('data-date')).toBe('2026-12-03');
    expect(
      requests('/filters').some(u => {
        const q = query(u);
        return q.age_group_id === '3' && q.on_date === '2026-12-03';
      })
    ).toBe(true);
    expect(
      w.find('[data-testid="tournament-conference-select"]').exists()
    ).toBe(true);
  });

  it('a conference change does not throw away the new day’s filters', async () => {
    let release;
    const gate = new Promise(r => {
      release = r;
    });
    const base = {
      facets_available: true,
      age_groups: ages,
      groups: [],
      days: DAYS,
      conferences: CONFERENCES,
      today: '2026-11-28',
    };
    const w = await mountAt('/tournaments/9', {
      filters: q =>
        q.on_date === '2026-12-03'
          ? gate.then(() => ({ ...base, unplaced: { count: 9, total: 100 } }))
          : { ...base, unplaced: { count: 7, total: 120 } },
      matchesFor: () => [mkMatch('2026-12-03', '15:00')],
    });
    await w.find('[data-testid="day-next"]').trigger('click');
    // While the day's filters are in flight, a conference is chosen.
    await w.find('[data-testid="tournament-conference-select"]').setValue('21');
    release();
    await flushPromises();
    expect(w.find('[data-testid="tournament-unplaced-note"]').text()).toContain(
      '9 of 100 teams'
    );
  });

  it('venue time only where the zone is said: day mode yes, sectioned list no', async () => {
    const dayMode = await mountAt('/tournaments/9', {
      matchesFor: () => [mkMatch('2026-12-02', '15:00')],
    });
    expect(
      dayMode.findComponent({ name: 'TournamentMatchRow' }).props('timeZone')
    ).toBe('America/Phoenix');
    dayMode.unmount();
    wrapper = null;

    const sectioned = await mountAt('/tournaments/9', {
      filters: () => ({ facets_available: true, age_groups: ages, groups: [] }),
      matchesFor: () => [mkMatch('2026-12-02', '15:00')],
    });
    expect(
      sectioned.findComponent({ name: 'TournamentMatchRow' }).props('timeZone')
    ).toBe(null);
  });

  it('"today" is the venue’s date from its zone, not the server’s', async () => {
    // 05:00 UTC on Dec 3 is still the evening of Dec 2 in Mesa; the server
    // says Dec 3.
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-12-03T05:00:00Z'));
    const w = await mountAt('/tournaments/9', {
      filters: () => ({
        facets_available: true,
        age_groups: ages,
        groups: [],
        days: DAYS,
        conferences: CONFERENCES,
        today: '2026-12-03',
      }),
    });
    expect(selectedChip(w).attributes('data-date')).toBe('2026-12-02');
    expect(
      w
        .find('[data-testid="day-chip"][data-today="true"]')
        .attributes('data-date')
    ).toBe('2026-12-02');
  });
});

describe('the view mode in the URL (SB-2170)', () => {
  it('a ?view=conferences link opens on Conferences, filters kept', async () => {
    const w = await mountAt(
      '/tournaments/9?day=2026-12-02&age=3&view=conferences'
    );
    expect(w.vm.viewMode).toBe('conferences');
    expect(history.path()).toBe(
      '/tournaments/9?day=2026-12-02&age=3&view=conferences'
    );
  });

  it('switching view is a history entry; Back returns to List', async () => {
    const w = await mountAt('/tournaments/9');
    expect(w.vm.viewMode).toBe('list');
    expect(history.path()).toBe('/tournaments/9?day=2026-12-02&age=3');

    await w.find('[data-testid="view-conferences"]').trigger('click');
    await flushPromises();
    expect(w.vm.viewMode).toBe('conferences');
    expect(history.path()).toBe(
      '/tournaments/9?day=2026-12-02&age=3&view=conferences'
    );

    history.back();
    await flushPromises();
    expect(w.vm.viewMode).toBe('list');
    expect(history.path()).toBe('/tournaments/9?day=2026-12-02&age=3');
  });

  it('a view this tournament does not offer opens List and leaves the link', async () => {
    const w = await mountAt('/tournaments/9?view=standings');
    expect(w.vm.viewMode).toBe('list');
    expect(history.path()).not.toContain('view=');
  });
});
