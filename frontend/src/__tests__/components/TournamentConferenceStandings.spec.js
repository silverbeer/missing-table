/**
 * TournamentConferenceStandings.vue — conference vs conference (SB-1971).
 *
 * The table is the server's; the component asks for the selected league and
 * age group, highlights the viewer's conference, renders absent as absent
 * (no PPM is "—", never 0.00), and always states its denominator.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ apiRequest }),
}));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://test.example',
}));

import TournamentConferenceStandings from '@/components/TournamentConferenceStandings.vue';
import {
  coverageSentence,
  initialConferenceLeague,
  shortConferenceName,
} from '@/utils/conferenceStandings';

const AGES = [
  { id: 5, name: 'U17' },
  { id: 3, name: 'U15' },
];

const row = (id, name, over = {}) => ({
  id,
  name,
  mp: 2,
  w: 1,
  d: 1,
  l: 0,
  gf: 3,
  ga: 1,
  gd: 2,
  pts: 4,
  ppg: 2,
  ...over,
});

const COVERAGE = {
  counted: 55,
  total: 62,
  same_conference: 0,
  other_league: 6,
  unplaced: 1,
  to_play: 10,
};

const payload = (over = {}) => ({
  league: 'homegrown',
  label: 'Homegrown',
  conferences: [
    row(1, 'Northeast'),
    row(2, 'Florida', {
      mp: 0,
      w: 0,
      d: 0,
      l: 0,
      gf: 0,
      ga: 0,
      gd: 0,
      pts: 0,
      ppg: null,
    }),
  ],
  coverage: COVERAGE,
  team_conference_id: 1,
  ...over,
});

const lastParams = () => new URL(apiRequest.mock.calls.at(-1)[0]).searchParams;

const mountIt = (props = {}) =>
  mount(TournamentConferenceStandings, {
    props: { tournamentId: 9, ageGroups: AGES, ...props },
    // The Instagram post (SB-2103) asks its own question; tested on its own.
    global: { stubs: { ConferenceTablePost: true } },
  });

beforeEach(() => {
  apiRequest.mockReset();
  apiRequest.mockResolvedValue(payload());
});

describe('TournamentConferenceStandings', () => {
  it('asks for the list league, age group and viewer team', async () => {
    mountIt({ initialLeague: 'Academy', initialAgeGroupId: 5, myTeamId: 19 });
    await flushPromises();
    const url = new URL(apiRequest.mock.calls[0][0]);
    expect(url.pathname).toBe('/api/tournaments/9/conference-standings');
    expect(url.searchParams.get('league')).toBe('academy');
    expect(url.searchParams.get('age_group_id')).toBe('5');
    expect(url.searchParams.get('team_id')).toBe('19');
  });

  it('defaults to Homegrown and every age group', async () => {
    mountIt();
    await flushPromises();
    expect(lastParams().get('league')).toBe('homegrown');
    expect(lastParams().has('age_group_id')).toBe(false);
  });

  it('refetches when the league or age changes', async () => {
    const w = mountIt();
    await flushPromises();
    await w.find('[data-league="ppp"]').trigger('click');
    await flushPromises();
    expect(lastParams().get('league')).toBe('ppp');
    const u15 = w
      .findAll('[data-testid="conference-age-option"]')
      .find(b => b.text() === 'U15');
    await u15.trigger('click');
    await flushPromises();
    expect(lastParams().get('age_group_id')).toBe('3');
  });

  it('highlights the viewer conference', async () => {
    const w = mountIt({ myTeamId: 19 });
    await flushPromises();
    const mine = w.find('[data-mine="true"]');
    expect(mine.attributes('data-conference-id')).toBe('1');
    expect(mine.text()).toContain('Yours');
  });

  it('renders no matches as absent, not zero', async () => {
    const w = mountIt();
    await flushPromises();
    const florida = w.find('[data-conference-id="2"]');
    expect(florida.text()).toContain('—');
    expect(florida.text()).not.toContain('0.00');
    // An unranked row carries no position.
    expect(florida.find('td').text()).toBe('');
  });

  it('states its denominator', async () => {
    const w = mountIt();
    await flushPromises();
    const text = w.find('[data-testid="conference-standings-coverage"]').text();
    expect(text).toContain('From 55 of 62 finished matches');
    expect(text).toContain('6 against another league');
  });

  it('says so in words when no conference of the league plays', async () => {
    apiRequest.mockResolvedValue(
      payload({ league: 'ppp', label: 'Pro Player Pathway', conferences: [] })
    );
    const w = mountIt({ initialAgeGroupId: 3 });
    await flushPromises();
    expect(w.find('[data-testid="conference-standings-empty"]').text()).toBe(
      'No Pro Player Pathway conferences play at U15 at this tournament.'
    );
    expect(w.find('table').exists()).toBe(false);
  });

  it('shows a retry on failure', async () => {
    apiRequest.mockRejectedValueOnce(new Error('boom'));
    const w = mountIt();
    await flushPromises();
    expect(w.find('[data-testid="conference-standings-error"]').exists()).toBe(
      true
    );
    await w
      .find('[data-testid="conference-standings-error"] button')
      .trigger('click');
    await flushPromises();
    expect(w.find('table').exists()).toBe(true);
  });

  it('keeps only the newest answer', async () => {
    let resolveFirst;
    apiRequest.mockReturnValueOnce(new Promise(r => (resolveFirst = r)));
    const w = mountIt();
    await w.find('[data-league="academy"]').trigger('click');
    await flushPromises();
    resolveFirst(payload({ label: 'Stale' }));
    await flushPromises();
    expect(
      w.find('[data-testid="conference-standings-coverage"]').text()
    ).toContain('Homegrown');
  });
});

describe('conferenceStandings utils', () => {
  it('maps the list league', () => {
    expect(initialConferenceLeague('Academy')).toBe('academy');
    expect(initialConferenceLeague('Homegrown')).toBe('homegrown');
    expect(initialConferenceLeague(null)).toBe('homegrown');
  });

  it('shortens PPP names only in the PPP table', () => {
    expect(shortConferenceName('Northeast (Pro Player Pathway)', 'ppp')).toBe(
      'Northeast'
    );
    expect(
      shortConferenceName('Northeast (Pro Player Pathway)', 'homegrown')
    ).toBe('Northeast (Pro Player Pathway)');
  });

  it('describes an empty league', () => {
    expect(coverageSentence({ total: 0, to_play: 3 }, 'Academy')).toBe(
      'No finished Academy matches between conferences yet. 3 matches still to play.'
    );
  });

  it('lists each reason a match is left out', () => {
    expect(
      coverageSentence(
        {
          counted: 3,
          total: 6,
          other_league: 1,
          unplaced: 1,
          same_conference: 1,
        },
        'Homegrown'
      )
    ).toBe(
      'From 3 of 6 finished matches involving Homegrown teams. Left out: 1 against another league, 1 against a team in no conference, 1 within one conference.'
    );
  });

  it('offers the table to Instagram with the page filter and conferences (SB-2103)', async () => {
    const w = mountIt({
      initialAgeGroupId: AGES[0].id,
      initialConferenceId: 5,
    });
    await flushPromises();
    const post = w.findComponent({ name: 'ConferenceTablePost' });
    expect(post.exists()).toBe(true);
    expect(post.props('ageGroupId')).toBe(AGES[0].id);
    expect(post.props('initialConferenceId')).toBe(5);
    expect(post.props('conferences').length).toBeGreaterThan(0);
  });
});

// SB-2122: a tournament that scores shootouts (MLS NEXT Fest) says so, and
// shows which way its draws went on penalties. Every other one is unchanged.
describe('TournamentConferenceStandings — shootout points', () => {
  const headers = w => w.findAll('thead th').map(th => th.text());

  it('adds PKW / PKL and a note where the tournament scores shootouts', async () => {
    apiRequest.mockResolvedValue(
      payload({
        shootout_points: true,
        conferences: [row(1, 'Northeast', { d: 1, sw: 1, sl: 0, pts: 5 })],
      })
    );
    const w = mountIt();
    await flushPromises();
    expect(headers(w)).toEqual(expect.arrayContaining(['PKW', 'PKL']));
    const cells = w
      .find('[data-testid="conference-row"]')
      .findAll('td')
      .map(td => td.text());
    const pkw = headers(w).indexOf('PKW');
    expect(cells[pkw]).toBe('1');
    expect(
      w.find('[data-testid="conference-standings-shootout-note"]').text()
    ).toContain('shootout winner 2');
  });

  it('has neither without the flag', async () => {
    const w = mountIt();
    await flushPromises();
    expect(headers(w)).not.toContain('PKW');
    expect(
      w.find('[data-testid="conference-standings-shootout-note"]').exists()
    ).toBe(false);
  });
});
