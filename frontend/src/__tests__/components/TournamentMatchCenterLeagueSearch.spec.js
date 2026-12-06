/**
 * TournamentMatchCenter.vue — league toggle, stage filter and team search on
 * a large tournament (SB-1870), with the view in the URL.
 *
 * Fixtures are scraped matches with no user data; the harness is the one in
 * TournamentMatchCenterDays.spec.js, plus `/teams`.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ apiRequest, isAuthenticated: { value: false } }),
}));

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
  { id: 22, name: 'Florida', league: 'Homegrown', team_count: 8 },
  { id: 31, name: 'Northeast', league: 'Academy', team_count: 9 },
];
const LEAGUES = [
  { league: 'Homegrown', match_count: 24, team_count: 60 },
  { league: 'Academy', match_count: 18, team_count: 40 },
];
const STAGES = [
  { key: 'showcase', label: 'Showcase', count: 30 },
  { key: 'ad_cup', label: 'AD Cup', count: 6 },
];
const IFA = {
  team_id: 88,
  name: 'IFA',
  club_id: 7,
  club_name: 'IFA',
  logo_url: null,
  age_groups: [U16],
  league: 'Homegrown',
};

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

function fakeHistory(start) {
  const entries = [start];
  let index = 0;
  const sync = () => {
    const [pathname, q] = entries[index].split('?');
    window.location.pathname = pathname;
    window.location.search = q ? `?${q}` : '';
  };
  sync();
  const push = vi
    .spyOn(window.history, 'pushState')
    .mockImplementation((_s, _t, url) => {
      entries.splice(index + 1);
      entries.push(url);
      index += 1;
      sync();
    });
  const replace = vi
    .spyOn(window.history, 'replaceState')
    .mockImplementation((_s, _t, url) => {
      entries[index] = url;
      sync();
    });
  const go = delta => {
    index = Math.max(0, Math.min(entries.length - 1, index + delta));
    sync();
    window.dispatchEvent(new PopStateEvent('popstate', { state: null }));
  };
  return {
    push,
    replace,
    back: () => go(-1),
    forward: () => go(1),
    path: () => entries[index],
    entries: () => entries.slice(),
  };
}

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
    teams = () => [IFA],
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
      leagues: LEAGUES,
      stages: STAGES,
      unstaged_count: 284,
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
    if (u.pathname.endsWith('/teams')) {
      return Promise.resolve(teams(query(url)));
    }
    if (u.pathname.endsWith('/api/tournaments')) {
      return Promise.resolve([FEST]);
    }
    return Promise.reject(new Error(`unexpected ${u.pathname}`));
  });
  history = fakeHistory(path);
  wrapper = mount(TournamentMatchCenter, {
    global: { stubs: { MatchDetailView: true } },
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
});

const toggle = w => w.find('[data-testid="tournament-league-toggle"]');
const league = (w, key) =>
  w.find(`[data-testid="league-option"][data-league="${key}"]`);
const conferenceIds = w =>
  w
    .find('[data-testid="tournament-conference-select"]')
    .findAll('option')
    .map(o => o.attributes('value'));
const searchFor = async (w, text) => {
  const input = w.find('[data-testid="team-search-input"]');
  await input.trigger('focus');
  await input.setValue(text);
  // Past the search's 250ms pause.
  await new Promise(r => setTimeout(r, 300));
  await flushPromises();
};
const pickFirstResult = async w => {
  await w.find('[data-testid="team-search-input"]').trigger('keydown', {
    key: 'Enter',
  });
  await flushPromises();
};
const ifaMatches = () => [
  mkMatch('2026-12-02', '15:00', {
    age_group: U16,
    home_team: { id: 88, name: 'IFA' },
    home_team_club: { id: 7, name: 'IFA', logo_url: null },
  }),
  mkMatch('2026-12-02', '19:00', {
    age_group: U16,
    away_team: { id: 88, name: 'IFA' },
  }),
  mkMatch('2026-12-04', '16:00', {
    age_group: U16,
    home_team: { id: 88, name: 'IFA' },
  }),
];
// The page a query asks for: a team's schedule, or one ordinary match.
const byQuery = q =>
  q.team_id === '88'
    ? ifaMatches()
    : [mkMatch(q.on_date || '2026-12-02', '15:00')];

describe('league toggle', () => {
  it('sits in the sticky bar with counts, All counting the open day', async () => {
    const w = await mountAt('/tournaments/9', { matchesFor: byQuery });
    const bar = w.find('[data-testid="tournament-sticky-bar"]');
    expect(bar.find('[data-testid="tournament-league-toggle"]').exists()).toBe(
      true
    );
    expect(
      toggle(w)
        .findAll('[data-testid="league-option"]')
        .map(o => o.text())
    ).toEqual(['All40', 'Homegrown24', 'Academy18']);
    expect(league(w, 'all').attributes('aria-pressed')).toBe('true');
    expect(lastMatchesQuery().league).toBeUndefined();
  });

  it('sends the league, narrows the conferences, and puts it in the URL', async () => {
    const w = await mountAt('/tournaments/9', { matchesFor: byQuery });
    expect(conferenceIds(w)).toEqual(['', '22', '21', '31']);
    await league(w, 'academy').trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().league).toBe('Academy');
    expect(lastMatchesQuery().on_date).toBe('2026-12-02');
    expect(conferenceIds(w)).toEqual(['', '31']);
    expect(history.path()).toBe(
      '/tournaments/9?day=2026-12-02&age=3&league=academy'
    );
    expect(league(w, 'academy').attributes('aria-pressed')).toBe('true');
  });

  it('drops a conference of the other league', async () => {
    const w = await mountAt('/tournaments/9?day=2026-12-02&age=3&conf=21', {
      matchesFor: byQuery,
    });
    expect(lastMatchesQuery().conference_id).toBe('21');
    await league(w, 'academy').trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().conference_id).toBeUndefined();
    expect(lastMatchesQuery().league).toBe('Academy');
    expect(history.path()).not.toContain('conf=');
  });

  it('keeps a conference of the same league', async () => {
    const w = await mountAt('/tournaments/9?day=2026-12-02&age=3&conf=21', {
      matchesFor: byQuery,
    });
    await league(w, 'homegrown').trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().conference_id).toBe('21');
    expect(lastMatchesQuery().league).toBe('Homegrown');
  });

  it('offers a way back to both leagues from an empty day', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: q => (q.league ? [] : byQuery(q)),
    });
    await league(w, 'homegrown').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="tournament-page-empty"]').text()).toBe(
      'No U15 Homegrown matches on Wednesday, December 2.'
    );
    await w
      .find('[data-testid="tournament-empty-all-leagues"]')
      .trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().league).toBeUndefined();
  });
});

describe('stage filter', () => {
  it('sends the stage and puts it in the URL; no-stage matches are a note', async () => {
    const w = await mountAt('/tournaments/9', { matchesFor: byQuery });
    expect(w.find('[data-testid="tournament-unstaged-note"]').text()).toBe(
      "284 matches don't have a stage yet."
    );
    await w
      .find('[data-testid="stage-chip"][data-stage="ad_cup"]')
      .trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().stage).toBe('ad_cup');
    expect(history.path()).toContain('stage=ad_cup');
    await w.find('[data-testid="stage-chip"][data-stage=""]').trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().stage).toBeUndefined();
  });

  it("a group is sent with its option's round (SB-1875)", async () => {
    const w = await mountAt('/tournaments/9?day=2026-12-02&age=3', {
      matchesFor: byQuery,
      filters: () => ({
        facets_available: true,
        age_groups: [{ id: 3, name: 'U15', matches: 400, matches_on_date: 40 }],
        groups: [
          // An older API's option: no round, so the group stage's.
          { key: 'HD · A', division: 'HD', label: 'A', matches: 6 },
          {
            key: 'AD · Cup Bracket A',
            division: 'AD',
            label: 'Bracket A',
            stage: 'ad_cup',
            round: 'round_of_16',
            matches: 2,
          },
        ],
        days: DAYS,
        conferences: CONFERENCES,
        unplaced: null,
        leagues: LEAGUES,
        stages: [
          { key: 'group_stage', label: 'Group stage', count: 9 },
          { key: 'ad_cup', label: 'AD Cup', count: 2 },
        ],
      }),
    });
    await w
      .find('[data-testid="stage-chip"][data-stage="ad_cup"]')
      .trigger('click');
    await flushPromises();
    const select = w.find('[data-testid="tournament-group-select"]');
    expect(select.findAll('option').map(o => o.text())).toEqual([
      'All groups',
      'Bracket A (2)',
    ]);
    await select.setValue('AD · Cup Bracket A');
    await flushPromises();
    expect(lastMatchesQuery()).toMatchObject({
      stage: 'ad_cup',
      group: 'AD · Cup Bracket A',
      round: 'round_of_16',
    });
    await w.find('[data-testid="stage-chip"][data-stage=""]').trigger('click');
    await flushPromises();
    await w.find('[data-testid="tournament-group-select"]').setValue('HD · A');
    await flushPromises();
    expect(lastMatchesQuery()).toMatchObject({
      group: 'HD · A',
      round: 'group_stage',
    });
  });

  it('choosing another stage clears the group and hides Group', async () => {
    const w = await mountAt(
      '/tournaments/9?day=2026-12-02&age=3&group=HD%20%C2%B7%20A',
      {
        matchesFor: byQuery,
        filters: () => ({
          facets_available: true,
          age_groups: [
            { id: 3, name: 'U15', matches: 400, matches_on_date: 40 },
          ],
          groups: [{ key: 'HD · A', division: 'HD', label: 'A', matches: 6 }],
          days: DAYS,
          conferences: CONFERENCES,
          unplaced: null,
          leagues: LEAGUES,
          stages: [
            { key: 'group_stage', label: 'Group stage', count: 9 },
            ...STAGES,
          ],
        }),
      }
    );
    expect(w.find('[data-testid="tournament-group-select"]').exists()).toBe(
      true
    );
    await w
      .find('[data-testid="stage-chip"][data-stage="showcase"]')
      .trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().stage).toBe('showcase');
    expect(lastMatchesQuery().group).toBeUndefined();
    expect(lastMatchesQuery().round).toBeUndefined();
    expect(history.path()).not.toContain('group=');
    expect(w.find('[data-testid="tournament-group-select"]').exists()).toBe(
      false
    );
  });

  it('a link with a group under another stage drops the group', async () => {
    await mountAt(
      '/tournaments/9?day=2026-12-02&age=3&stage=showcase&group=HD%20%C2%B7%20A',
      {
        matchesFor: byQuery,
        filters: () => ({
          facets_available: true,
          age_groups: [
            { id: 3, name: 'U15', matches: 400, matches_on_date: 40 },
          ],
          groups: [{ key: 'HD · A', division: 'HD', label: 'A', matches: 6 }],
          days: DAYS,
          conferences: CONFERENCES,
          unplaced: null,
          leagues: LEAGUES,
          stages: [
            { key: 'group_stage', label: 'Group stage', count: 9 },
            ...STAGES,
          ],
        }),
      }
    );
    expect(lastMatchesQuery().stage).toBe('showcase');
    expect(lastMatchesQuery().group).toBeUndefined();
  });
});

describe('team search → one team’s schedule', () => {
  it('asks /teams and shows the team’s whole tournament by day', async () => {
    const w = await mountAt('/tournaments/9', { matchesFor: byQuery });
    await searchFor(w, 'ifa');
    expect(query(requests('/teams').at(-1))).toMatchObject({ q: 'ifa' });
    await pickFirstResult(w);

    // Every day, at the team's own age (it does not play U15).
    expect(lastMatchesQuery()).toMatchObject({
      team_id: '88',
      age_group_id: '4',
    });
    expect(lastMatchesQuery().on_date).toBeUndefined();
    expect(lastMatchesQuery().league).toBeUndefined();
    expect(history.path()).toBe('/tournaments/9?age=4&team=88');

    expect(w.find('[data-testid="tournament-day-strip"]').exists()).toBe(false);
    expect(w.find('[data-testid="tournament-league-toggle"]').exists()).toBe(
      false
    );
    expect(w.find('[data-testid="tournament-team-chip"]').text()).toContain(
      'Showing IFA · HG · U16'
    );
    const days = w.findAll('[data-testid="tournament-team-day"]');
    expect(days).toHaveLength(2);
    expect(
      days[0].findAll('[data-testid="tournament-match-row"]')
    ).toHaveLength(2);
    expect(w.findAll('[data-testid="tournament-time-slot"]')).toHaveLength(0);
  });

  it('keeps the age on screen when the team plays it', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: byQuery,
      teams: () => [{ ...IFA, age_groups: [U15, U16] }],
    });
    await searchFor(w, 'ifa');
    await pickFirstResult(w);
    expect(lastMatchesQuery().age_group_id).toBe('3');
  });

  it('a team with several ages switches between them (SB-1892)', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: byQuery,
      teams: () => [{ ...IFA, age_groups: [U16, U15] }],
    });
    await searchFor(w, 'ifa');
    await pickFirstResult(w);
    const ages = w.findAll('[data-testid="tournament-team-age"]');
    expect(ages.map(a => a.text())).toEqual(['U15', 'U16']); // youngest first
    const pressed = () =>
      w
        .findAll('[data-testid="tournament-team-age"]')
        .filter(a => a.attributes('aria-pressed') === 'true')
        .map(a => a.text());
    expect(pressed()).toEqual(['U15']);

    await ages[1].trigger('click');
    await flushPromises();
    expect(lastMatchesQuery()).toMatchObject({
      team_id: '88',
      age_group_id: '4',
    });
    expect(history.path()).toContain('age=4');
    expect(pressed()).toEqual(['U16']);
    expect(w.find('[data-testid="tournament-team-chip"]').text()).toContain(
      'IFA · HG · U16'
    );
  });

  it('an age chip in the search opens the team at that age (SB-1892)', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: byQuery,
      teams: () => [{ ...IFA, age_groups: [U15, U16] }],
    });
    await searchFor(w, 'ifa');
    const chips = w.findAll('[data-testid="team-search-age"]');
    expect(chips.map(c => c.text())).toEqual(['U15', 'U16']);
    await chips[1].trigger('click');
    await flushPromises();
    expect(lastMatchesQuery()).toMatchObject({
      team_id: '88',
      age_group_id: '4',
    });
  });

  it('a one-age team has no age switch', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: byQuery,
      teams: () => [{ ...IFA, age_groups: [U16] }],
    });
    await searchFor(w, 'ifa');
    expect(w.find('[data-testid="team-search-age"]').exists()).toBe(false);
    await pickFirstResult(w);
    expect(w.find('[data-testid="tournament-team-ages"]').exists()).toBe(false);
  });

  it('the chip puts the previous view back', async () => {
    const w = await mountAt(
      '/tournaments/9?day=2026-12-03&age=3&league=academy',
      {
        matchesFor: byQuery,
      }
    );
    await searchFor(w, 'ifa');
    await pickFirstResult(w);
    await w.find('[data-testid="tournament-team-chip"]').trigger('click');
    await flushPromises();
    expect(lastMatchesQuery()).toMatchObject({
      on_date: '2026-12-03',
      age_group_id: '3',
      league: 'Academy',
    });
    expect(lastMatchesQuery().team_id).toBeUndefined();
    expect(history.path()).toBe(
      '/tournaments/9?day=2026-12-03&age=3&league=academy'
    );
    expect(w.find('[data-testid="tournament-team-chip"]').exists()).toBe(false);
    expect(selectedChip(w).attributes('data-date')).toBe('2026-12-03');
  });

  it('back and forward leave and re-enter the team, keeping its name', async () => {
    const w = await mountAt('/tournaments/9', { matchesFor: byQuery });
    await searchFor(w, 'ifa');
    await pickFirstResult(w);
    history.back();
    await flushPromises();
    expect(lastMatchesQuery().team_id).toBeUndefined();
    expect(lastMatchesQuery().on_date).toBe('2026-12-02');
    expect(w.find('[data-testid="tournament-team-chip"]').exists()).toBe(false);
    history.forward();
    await flushPromises();
    expect(lastMatchesQuery().team_id).toBe('88');
    expect(w.find('[data-testid="tournament-team-chip"]').text()).toContain(
      'IFA · HG · U16'
    );
  });

  it('opens a team from a link and names it from its matches', async () => {
    const w = await mountAt('/tournaments/9?age=4&team=88', {
      matchesFor: byQuery,
    });
    expect(lastMatchesQuery()).toMatchObject({
      team_id: '88',
      age_group_id: '4',
    });
    expect(lastMatchesQuery().on_date).toBeUndefined();
    expect(history.path()).toBe('/tournaments/9?age=4&team=88');
    expect(w.find('[data-testid="tournament-team-chip"]').text()).toContain(
      'Showing IFA · U16'
    );
    // Nothing to go back to: clearing opens the age's default day.
    await w.find('[data-testid="tournament-team-chip"]').trigger('click');
    await flushPromises();
    expect(lastMatchesQuery()).toMatchObject({
      on_date: '2026-12-02',
      age_group_id: '4',
    });
    expect(history.path()).toBe('/tournaments/9?day=2026-12-02&age=4');
  });

  it('names the side from a match when the link carries none (SB-2054)', async () => {
    // "NEFC", "NEFC Academy" and "NEFC South" all play U19 at Fest: the chip
    // says which side, from the team's own side of its matches.
    const w = await mountAt('/tournaments/9?age=4&team=88', {
      matchesFor: q =>
        q.team_id === '88'
          ? ifaMatches().map(m => ({
              ...m,
              home_team_league: m.home_team?.id === 88 ? 'Academy' : null,
              away_team_league: m.away_team?.id === 88 ? 'Academy' : null,
            }))
          : byQuery(q),
    });
    expect(w.find('[data-testid="tournament-team-chip"]').text()).toContain(
      'Showing IFA · AD · U16'
    );
  });

  it('leaves the side out when it is not known (SB-2054)', async () => {
    const w = await mountAt('/tournaments/9?age=4&team=88', {
      matchesFor: byQuery,
    });
    const chip = w.find('[data-testid="tournament-team-chip"]').text();
    expect(chip).toContain('IFA · U16');
    expect(chip).not.toMatch(/\b(HG|AD)\b/);
  });

  it('a team with no matches says so, not a spinner', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: q => (q.team_id ? [] : byQuery(q)),
    });
    await searchFor(w, 'ifa');
    await pickFirstResult(w);
    expect(w.find('[data-testid="tournament-page-empty"]').text()).toBe(
      'No IFA · HG · U16 matches in this tournament yet.'
    );
  });
});

describe('team age from its own matches', () => {
  it('a team link without ages asks every age first, then the team’s own', async () => {
    // Plays up: listed at U16 only, while the page would open on U15.
    await mountAt('/tournaments/9?team=88', { matchesFor: byQuery });
    const teamQueries = requests('/matches').map(query);
    expect(teamQueries[0].team_id).toBe('88');
    expect(teamQueries[0].age_group_id).toBeUndefined();
    expect(lastMatchesQuery()).toMatchObject({
      team_id: '88',
      age_group_id: '4',
    });
    expect(history.path()).toBe('/tournaments/9?age=4&team=88');
  });

  it('a link naming an age the team does not play is corrected', async () => {
    await mountAt('/tournaments/9?age=3&team=88', { matchesFor: byQuery });
    expect(lastMatchesQuery().age_group_id).toBe('4');
  });
});

describe('an empty list outside a day', () => {
  const NO_DAYS = () => ({
    facets_available: true,
    age_groups: [{ id: 3, name: 'U15', matches: 400 }],
    groups: [],
    conferences: CONFERENCES,
    unplaced: null,
    leagues: LEAGUES,
    stages: STAGES,
  });

  it('names the league and stage and offers both ways out', async () => {
    const w = await mountAt(
      '/tournaments/9?age=3&league=homegrown&stage=ad_cup',
      {
        filters: NO_DAYS,
        matchesFor: q => (q.league || q.stage ? [] : byQuery(q)),
      }
    );
    expect(lastMatchesQuery().on_date).toBeUndefined();
    expect(w.find('[data-testid="tournament-page-empty"]').text()).toBe(
      'No U15 Homegrown AD Cup matches.'
    );
    await w
      .find('[data-testid="tournament-empty-all-stages"]')
      .trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().stage).toBeUndefined();
    await w
      .find('[data-testid="tournament-empty-all-leagues"]')
      .trigger('click');
    await flushPromises();
    expect(lastMatchesQuery().league).toBeUndefined();
    expect(w.findAll('[data-testid="tournament-match-row"]')).toHaveLength(1);
  });
});

describe('URL round trip', () => {
  it('opens league and stage from a link', async () => {
    const w = await mountAt(
      '/tournaments/9?day=2026-12-03&age=3&league=academy&stage=ad_cup',
      { matchesFor: byQuery }
    );
    expect(requests('/matches')).toHaveLength(1);
    expect(lastMatchesQuery()).toMatchObject({
      on_date: '2026-12-03',
      league: 'Academy',
      stage: 'ad_cup',
    });
    expect(league(w, 'academy').attributes('aria-pressed')).toBe('true');
    expect(
      w
        .find('[data-testid="stage-chip"][data-stage="ad_cup"]')
        .attributes('aria-pressed')
    ).toBe('true');
    expect(history.path()).toBe(
      '/tournaments/9?day=2026-12-03&age=3&league=academy&stage=ad_cup'
    );
  });

  it('back undoes a league change', async () => {
    const w = await mountAt('/tournaments/9', { matchesFor: byQuery });
    await league(w, 'homegrown').trigger('click');
    await flushPromises();
    history.back();
    await flushPromises();
    expect(lastMatchesQuery().league).toBeUndefined();
    expect(league(w, 'all').attributes('aria-pressed')).toBe('true');
    history.forward();
    await flushPromises();
    expect(lastMatchesQuery().league).toBe('Homegrown');
  });

  it('drops a league or stage the tournament does not offer', async () => {
    await mountAt(
      '/tournaments/9?day=2026-12-02&age=3&league=academy&stage=bogus',
      {
        matchesFor: byQuery,
        filters: () => ({
          facets_available: true,
          age_groups: [
            { id: 3, name: 'U15', matches: 400, matches_on_date: 40 },
          ],
          groups: [],
          days: DAYS,
          conferences: CONFERENCES,
          unplaced: null,
          stages: STAGES,
        }),
      }
    );
    expect(lastMatchesQuery().league).toBeUndefined();
    expect(lastMatchesQuery().stage).toBeUndefined();
    expect(history.path()).toBe('/tournaments/9?day=2026-12-02&age=3');
  });
});

describe('an API without the new facets', () => {
  it('shows no league toggle or stage control and sends neither', async () => {
    const w = await mountAt('/tournaments/9', {
      matchesFor: byQuery,
      filters: () => ({
        facets_available: true,
        age_groups: [{ id: 3, name: 'U15', matches: 400, matches_on_date: 40 }],
        groups: [],
        days: DAYS,
        conferences: CONFERENCES,
        unplaced: null,
      }),
    });
    expect(w.find('[data-testid="tournament-league-toggle"]').exists()).toBe(
      false
    );
    expect(w.find('[data-testid="tournament-stage-filter"]').exists()).toBe(
      false
    );
    expect(w.find('[data-testid="tournament-unstaged-note"]').exists()).toBe(
      false
    );
    expect(lastMatchesQuery().league).toBeUndefined();
    expect(lastMatchesQuery().stage).toBeUndefined();
    // The day list and the search are still there.
    expect(w.findAll('[data-testid="tournament-match-row"]')).toHaveLength(1);
    expect(w.find('[data-testid="team-search-input"]').exists()).toBe(true);
  });
});

describe('empty state names a Showcase group as the Group control does (SB-1873)', () => {
  it('says "Group 17", not the stored key, inside the Showcase stage', async () => {
    const w = await mountAt(
      '/tournaments/9?day=2026-12-02&age=3&stage=showcase&group=Showcase%20%C2%B7%20Group%2017',
      {
        matchesFor: () => [],
        filters: () => ({
          facets_available: true,
          age_groups: [
            { id: 3, name: 'U15', matches: 400, matches_on_date: 40 },
          ],
          groups: [
            {
              key: 'Showcase · Group 17',
              division: 'Showcase',
              label: 'Group 17',
              stage: 'showcase',
              matches: 4,
            },
          ],
          days: DAYS,
          conferences: CONFERENCES,
          unplaced: null,
          leagues: LEAGUES,
          stages: STAGES,
        }),
      }
    );
    expect(w.find('[data-testid="tournament-page-empty"]').text()).toBe(
      'No U15 Showcase Group 17 matches on Wednesday, December 2.'
    );
  });
});
