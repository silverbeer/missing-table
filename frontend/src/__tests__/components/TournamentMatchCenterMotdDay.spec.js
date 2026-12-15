/**
 * TournamentMatchCenter — Match of the Day follows the viewed day (SB-1929).
 *
 * A Fest day's picks are set the day before. The banner is the pick for the
 * day chip being viewed, asked for with `?date=`, and asked for again when
 * another day opens; with no day chip it is today's, as it always was. The
 * row chips are the fetched day's.
 *
 * Every fixture is a scraped match with no user data: no scores, no rosters.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ apiRequest, isAuthenticated: { value: false } }),
}));

import { routerAtLocation } from '../helpers/routerHistory';
import TournamentMatchCenter from '@/components/TournamentMatchCenter.vue';
import { localDateKey } from '@/utils/tournamentStatus';

const TODAY = localDateKey();
const TOMORROW = (() => {
  const d = new Date(`${TODAY}T12:00:00`);
  d.setDate(d.getDate() + 1);
  return localDateKey(d);
})();

const U15 = { id: 2, name: 'U15' };

const mkMatch = (id, home, away, date) => ({
  id,
  match_date: date,
  scheduled_kickoff: null,
  match_status: 'scheduled',
  home_score: null,
  away_score: null,
  tournament_group: 'A',
  tournament_round: 'group_stage',
  age_group: U15,
  home_team: { id: id * 10, name: home },
  away_team: { id: id * 10 + 1, name: away },
});

const TODAY_PICKED = mkMatch(501, 'IFA', 'Cedar Stars', TODAY);
const TOMORROW_PICKED = mkMatch(601, 'Bolts', 'NEFC', TOMORROW);
const MATCHES = {
  [TODAY]: [TODAY_PICKED, mkMatch(502, 'Oakwood', 'Seacoast', TODAY)],
  [TOMORROW]: [TOMORROW_PICKED, mkMatch(602, 'Revolution', 'Valeo', TOMORROW)],
};

const pickFor = (match, blurb) => ({
  tournament_id: 12,
  match_date: match.match_date,
  age_group_id: U15.id,
  age_group: U15.name,
  blurb,
  reasons: null,
  match: {
    id: match.id,
    match_date: match.match_date,
    home_team_name: match.home_team.name,
    away_team_name: match.away_team.name,
    home_score: null,
    away_score: null,
    age_group_id: U15.id,
    age_group_name: U15.name,
  },
});

const PICKS = [
  pickFor(TODAY_PICKED, 'Today decider'),
  pickFor(TOMORROW_PICKED, 'Tomorrow decider'),
];

const parse = url => new URL(url, 'http://test.example');
const motdRequests = () =>
  apiRequest.mock.calls
    .map(([url]) => parse(url))
    .filter(u => u.pathname.endsWith('/motd'));

const FEST = {
  id: 12,
  name: 'MLS NEXT Fest',
  start_date: TODAY,
  end_date: TOMORROW,
  match_count: 2400,
  age_groups: [U15],
};

let wrapper = null;

async function mountFest({ days = [TODAY, TOMORROW] } = {}) {
  apiRequest.mockReset();
  apiRequest.mockImplementation(url => {
    const u = parse(url);
    const q = Object.fromEntries(u.searchParams.entries());
    if (u.pathname.endsWith('/api/seasons')) return Promise.resolve([]);
    if (u.pathname.endsWith('/motd')) {
      // As the API answers: `date` narrows to that day's picks.
      const picks = q.date ? PICKS.filter(p => p.match_date === q.date) : PICKS;
      return Promise.resolve({ tournament_id: 12, picks });
    }
    if (u.pathname.endsWith('/filters')) {
      return Promise.resolve({
        facets_available: true,
        age_groups: [{ ...U15, matches: 4, matches_on_date: 2 }],
        groups: [],
        days: days.map(date => ({ date, count: 2 })),
      });
    }
    if (u.pathname.endsWith('/matches')) {
      const all = q.on_date
        ? (MATCHES[q.on_date] ?? [])
        : [...MATCHES[TODAY], ...MATCHES[TOMORROW]];
      return Promise.resolve({
        matches: all,
        total: all.length,
        limit: Number(q.limit),
        offset: Number(q.offset),
      });
    }
    if (u.pathname.endsWith('/api/tournaments')) {
      return Promise.resolve([FEST]);
    }
    return Promise.resolve(null);
  });
  wrapper = mount(TournamentMatchCenter, {
    global: {
      plugins: [await routerAtLocation()],
      stubs: { MatchDetailView: true },
    },
  });
  await flushPromises();
  return wrapper;
}

const banners = w => w.findAll('[data-testid="motd-banner"]');
const bannerDay = w => banners(w)[0].find('[data-testid="motd-day"]').text();
const motdRows = w =>
  w
    .findAll('[data-testid="tournament-match-row"]')
    .filter(r => r.find('[data-variant="motd"]').exists());

// Banners start closed (SB-1935): open every one before reading its body.
const openBanners = async w => {
  for (const t of w.findAll(
    '[data-testid="motd-disclosure"][aria-expanded="false"]'
  )) {
    await t.trigger('click');
  }
};

const clickDay = async (w, date) => {
  const chip = w.find(`[data-testid="day-chip"][data-date="${date}"]`);
  expect(chip.exists(), `day chip ${date}`).toBe(true);
  await chip.trigger('click');
  await flushPromises();
};

// window.location is a plain object in this suite (see setup.js): a link is
// its pathname and search.
const openLink = path => {
  const [pathname, query] = path.split('?');
  window.location.pathname = pathname;
  window.location.search = query ? `?${query}` : '';
};

afterEach(() => {
  wrapper?.unmount();
  wrapper = null;
  delete window.location.pathname;
  window.location.search = '';
});

describe('Match of the Day — the viewed day (SB-1929)', () => {
  it("opens on today's pick, asked for by today's date", async () => {
    const w = await mountFest();
    expect(w.vm.selectedDay).toBe(TODAY);
    expect(motdRequests().at(-1).searchParams.get('date')).toBe(TODAY);
    expect(banners(w)).toHaveLength(1);
    await openBanners(w);
    expect(banners(w)[0].text()).toContain('Today decider');
    expect(bannerDay(w)).toContain('Today');
    expect(motdRows(w)).toHaveLength(1);
    expect(motdRows(w)[0].text()).toContain('Cedar Stars');
  });

  it("shows tomorrow's pick when tomorrow is the day viewed", async () => {
    const w = await mountFest();
    const before = motdRequests().length;

    await clickDay(w, TOMORROW);
    expect(w.vm.selectedDay).toBe(TOMORROW);

    // Asked for again, for the day now open.
    const after = motdRequests();
    expect(after.length).toBeGreaterThan(before);
    expect(after.at(-1).searchParams.get('date')).toBe(TOMORROW);

    expect(banners(w)).toHaveLength(1);
    await openBanners(w);
    expect(banners(w)[0].text()).toContain('Tomorrow decider');
    expect(banners(w)[0].text()).toContain('Bolts');
    expect(banners(w)[0].text()).not.toContain('IFA');
    expect(bannerDay(w)).toContain('Tomorrow');
    // The row chip is the fetched day's.
    expect(motdRows(w)).toHaveLength(1);
    expect(motdRows(w)[0].text()).toContain('NEFC');

    // And back.
    await clickDay(w, TODAY);
    expect(motdRequests().at(-1).searchParams.get('date')).toBe(TODAY);
    await openBanners(w);
    expect(banners(w)[0].text()).toContain('Today decider');
  });

  it('opens a link to tomorrow on tomorrow’s pick', async () => {
    openLink(`/tournaments/12?day=${TOMORROW}`);
    const w = await mountFest();
    expect(w.vm.selectedDay).toBe(TOMORROW);
    expect(motdRequests().at(-1).searchParams.get('date')).toBe(TOMORROW);
    expect(banners(w)).toHaveLength(1);
    await openBanners(w);
    expect(banners(w)[0].text()).toContain('Tomorrow decider');
  });

  it("falls back to today's pick, with no date asked, when there are no days", async () => {
    const w = await mountFest({ days: [] });
    expect(w.vm.selectedDay).toBe(null);
    expect(motdRequests().length).toBeGreaterThan(0);
    expect(motdRequests().every(u => !u.searchParams.has('date'))).toBe(true);
    expect(banners(w)).toHaveLength(1);
    await openBanners(w);
    expect(banners(w)[0].text()).toContain('Today decider');
    expect(bannerDay(w)).toBe('· Today');
  });
});

describe('Match of the Day — a late answer (SB-1929)', () => {
  it("drops a day's picks that arrive after another day opened", async () => {
    const w = await mountFest();
    const answer = apiRequest.getMockImplementation();
    // Tomorrow's picks hang until released.
    let release;
    apiRequest.mockImplementation(url => {
      const u = parse(url);
      if (
        u.pathname.endsWith('/motd') &&
        u.searchParams.get('date') === TOMORROW
      ) {
        return new Promise(resolve => {
          release = () => resolve({ picks: [PICKS[1]] });
        });
      }
      return answer(url);
    });

    await clickDay(w, TOMORROW);
    expect(release).toBeTypeOf('function');
    await clickDay(w, TODAY);
    release();
    await flushPromises();

    expect(w.vm.selectedDay).toBe(TODAY);
    expect(banners(w)).toHaveLength(1);
    await openBanners(w);
    expect(banners(w)[0].text()).toContain('Today decider');
    expect(motdRows(w)).toHaveLength(1);
    expect(motdRows(w)[0].text()).toContain('Cedar Stars');
  });
});
