/**
 * RenderDayCard (SB-2019): the render page's club-day and conference-table
 * Stories, keyed by a match and a side.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.hoisted(() => vi.fn());
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('../../stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

import RenderDayCard from '@/components/RenderDayCard.vue';

const MATCH = {
  id: 501,
  tournament_id: 9,
  match_date: '2026-12-05',
  age_group_id: 4,
  age_group_name: 'U15',
  home_team_id: 11,
  away_team_id: 22,
  home_team_club: { id: 7, name: 'IFA', logo_url: null },
  away_team_club: { id: 8, name: 'Oakwood', logo_url: null },
};

const DAY_MATCH = {
  id: 501,
  home_team: { id: 11, name: 'IFA' },
  away_team: { id: 22, name: 'Oakwood SC' },
  home_team_id: 11,
  away_team_id: 22,
  home_team_club: { id: 7 },
  away_team_club: { id: 8 },
  home_team_league: 'Homegrown',
  away_team_league: 'Homegrown',
  age_group: { name: 'U15' },
  match_status: 'scheduled',
  scheduled_kickoff: '2026-12-05T14:00:00Z',
  match_date: '2026-12-05',
};

const render = async (template, routes, extra = {}) => {
  apiRequest.mockImplementation(async url => {
    for (const [part, answer] of routes)
      if (String(url).includes(part)) return answer;
    return null;
  });
  const w = mount(RenderDayCard, {
    props: { template, match: MATCH, side: 'home', ...extra },
  });
  await flushPromises();
  return w;
};

beforeEach(() => apiRequest.mockReset());

describe('RenderDayCard', () => {
  it("draws the side's club's day as a Story", async () => {
    const w = await render('club-day-story', [
      ['/matches?', { matches: [DAY_MATCH] }],
    ]);
    const [url] = apiRequest.mock.calls[0];
    expect(url).toContain('/api/tournaments/9/matches?club_id=7');
    expect(url).toContain('on_date=2026-12-05');
    expect(w.find('[data-testid="ig-capture-card"]').exists()).toBe(true);
    expect(w.find('[data-format="story"]').exists()).toBe(true);
    expect(w.emitted('render-state').at(-1)).toEqual(['ready']);
  });

  it('a day with no club matches cannot be drawn', async () => {
    const w = await render('club-day-story', [['/matches?', { matches: [] }]]);
    expect(w.emitted('render-state').at(-1)).toEqual(['error:no-matches']);
  });

  it("draws the team's league conference table, its own conference lit", async () => {
    const w = await render('fest-conference-story', [
      [
        '/conference-standings?',
        {
          conferences: [
            {
              id: 1,
              name: 'Northeast',
              mp: 3,
              w: 2,
              d: 0,
              l: 1,
              gd: 2,
              pts: 6,
            },
            {
              id: 2,
              name: 'Southeast',
              mp: 3,
              w: 1,
              d: 0,
              l: 2,
              gd: -2,
              pts: 3,
            },
          ],
          team_conference_id: 1,
          coverage: { counted: 3, total: 9 },
        },
      ],
      ['/matches?', { matches: [DAY_MATCH] }],
    ]);
    const standings = apiRequest.mock.calls
      .map(([u]) => u)
      .find(u => u.includes('conference-standings'));
    expect(standings).toContain('league=homegrown');
    expect(standings).toContain('team_id=11');
    expect(standings).toContain('age_group_id=4');
    expect(w.find('[data-testid="fc-title"]').text()).toBe(
      'U15 HG Conferences'
    );
    expect(w.find('[data-testid="fc-row"][data-ours="true"]').text()).toContain(
      'Northeast'
    );
    expect(w.emitted('render-state').at(-1)).toEqual(['ready']);
  });

  it('draws the table as it stood after a day (SB-2112)', async () => {
    const w = await render(
      'fest-conference-story',
      [
        [
          '/conference-standings?',
          {
            conferences: [
              {
                id: 1,
                name: 'Northeast',
                mp: 2,
                w: 2,
                d: 0,
                l: 0,
                gd: 3,
                pts: 6,
                ppg: 3,
              },
            ],
            team_conference_id: 1,
            through: '2026-12-05',
            through_day: 1,
          },
        ],
        ['/matches?', { matches: [DAY_MATCH] }],
      ],
      { through: '2026-12-05' }
    );
    const standings = apiRequest.mock.calls
      .map(([u]) => u)
      .find(u => u.includes('conference-standings'));
    expect(standings).toContain('through=2026-12-05');
    expect(w.find('[data-testid="fc-as-of"]').text()).toBe(
      'After Day 1 · Sat Dec 5'
    );
    expect(w.find('[data-testid="fc-ppg"]').text()).toBe('3.00');
    expect(w.emitted('render-state').at(-1)).toEqual(['ready']);
  });

  it('a team in no conference league has no table', async () => {
    const w = await render('fest-conference-story', [
      [
        '/matches?',
        {
          matches: [{ ...DAY_MATCH, home_team_league: null }],
        },
      ],
    ]);
    expect(w.emitted('render-state').at(-1)).toEqual(['error:no-conference']);
  });

  it("draws the match's bracket as a Story (SB-2088)", async () => {
    apiRequest.mockReset();
    const bracketMatch = {
      ...MATCH,
      tournament_name: '2026 MLS NEXT Fest',
      age_group_name: 'U16',
      tournament_group: 'GA Cup Qualifier Bracket C',
    };
    apiRequest.mockResolvedValue({
      matches: [
        {
          id: 601,
          tournament_round: 'final',
          home_team: { id: 1, name: 'IFA' },
          away_team: { id: 2, name: 'NEFC' },
          match_status: 'scheduled',
          match_date: '2026-12-13',
        },
      ],
    });
    const w = mount(RenderDayCard, {
      props: { template: 'bracket-story', match: bracketMatch, side: 'home' },
    });
    await flushPromises();
    const u = new URL(apiRequest.mock.calls[0][0]);
    expect(u.pathname).toBe('/api/tournaments/9/matches');
    expect(u.searchParams.get('age_group_id')).toBe('4');
    expect(u.searchParams.get('group')).toBe('GA Cup Qualifier Bracket C');
    expect(w.find('[data-template="bracket"]').exists()).toBe(true);
    expect(w.find('[data-format="story"]').exists()).toBe(true);
    expect(w.emitted('render-state').at(-1)).toEqual(['ready']);
  });

  it('a match outside a bracket cannot draw one', async () => {
    const w = await render('bracket-story', []);
    expect(w.emitted('render-state').at(-1)).toEqual(['error:no-bracket']);
  });

  describe('conference day (SB-2102)', () => {
    const SHOWCASE = {
      ...MATCH,
      tournament_round: 'showcase',
      tournament_group: 'Fest - Showcase',
    };
    const OWN = {
      ...DAY_MATCH,
      home_team_conference_ids: [31],
      away_team_conference_ids: [32],
    };
    const DAY = [
      {
        ...OWN,
        id: 501,
        scheduled_kickoff: '2026-12-05T17:00:00Z',
      },
      {
        ...OWN,
        id: 502,
        home_team: { id: 33, name: 'NEFC' },
        away_team: { id: 34, name: 'FC Dallas' },
        home_team_conference_ids: [31],
        away_team_conference_ids: [],
        match_status: 'completed',
        home_score: 2,
        away_score: 1,
        scheduled_kickoff: '2026-12-05T15:00:00Z',
      },
    ];
    const routes = [
      ['team_id=11', { matches: [OWN] }],
      [
        '/conference-standings?',
        { conferences: [{ id: 31, name: 'Northeast' }] },
      ],
      ['conference_id=31', { matches: DAY }],
    ];
    const draw = async mode => {
      apiRequest.mockImplementation(async url => {
        for (const [part, answer] of routes)
          if (String(url).includes(part)) return answer;
        return null;
      });
      const w = mount(RenderDayCard, {
        props: {
          template: 'fest-conference-day-story',
          match: SHOWCASE,
          side: 'home',
          mode,
        },
      });
      await flushPromises();
      return w;
    };

    it("asks for the side's conference's matches at that age, stage and day", async () => {
      await draw('preview');
      const day = new URL(
        apiRequest.mock.calls
          .map(([u]) => u)
          .find(u => u.includes('conference_id='))
      );
      expect(day.searchParams.get('conference_id')).toBe('31');
      expect(day.searchParams.get('age_group_id')).toBe('4');
      expect(day.searchParams.get('stage')).toBe('showcase');
      expect(day.searchParams.get('on_date')).toBe('2026-12-05');
    });

    it('draws the schedule: kickoff order, the conference lit, no score made up', async () => {
      const w = await draw('preview');
      expect(
        w.find('[data-template="fest-conference-day-story"]').exists()
      ).toBe(true);
      expect(w.find('[data-testid="fcd-conference"]').text()).toBe(
        'Northeast HG'
      );
      const rows = w.findAll('[data-testid="fcd-row"]');
      expect(rows).toHaveLength(2);
      // The 15:00 match first; it has a score.
      expect(rows[0].text()).toContain('2–1');
      // No score is VS, never 0–0.
      expect(rows[1].find('[data-testid="fcd-score"]').text()).toBe('VS');
      expect(rows[1].findAll('.ours')).toHaveLength(1);
      expect(w.emitted('render-state').at(-1)).toEqual(['ready']);
    });

    it('says Results in result mode', async () => {
      const w = await draw('result');
      expect(w.find('[data-testid="fcd-eyebrow"]').text()).toContain('Results');
      expect(w.find('[data-testid="fcd-coverage"]').text()).toBe(
        '1 of 2 matches played'
      );
    });

    it('a side in no conference cannot draw one', async () => {
      routes[0][1] = { matches: [{ ...OWN, home_team_conference_ids: [] }] };
      const w = await draw('preview');
      routes[0][1] = { matches: [OWN] };
      expect(w.emitted('render-state').at(-1)).toEqual(['error:no-conference']);
    });
  });

  it('draws the all-ages table with the side’s conference lit (SB-2103)', async () => {
    const own = {
      ...DAY_MATCH,
      home_team_conference_ids: [2],
      away_team_conference_ids: [],
    };
    apiRequest.mockImplementation(async url => {
      if (String(url).includes('team_id=11')) return { matches: [own] };
      if (String(url).includes('/conference-standings?'))
        return {
          conferences: [
            {
              id: 1,
              name: 'Southeast',
              mp: 3,
              w: 2,
              d: 0,
              l: 1,
              gd: 2,
              pts: 6,
            },
            {
              id: 2,
              name: 'Northeast',
              mp: 3,
              w: 1,
              d: 0,
              l: 2,
              gd: -2,
              pts: 3,
            },
          ],
          team_conference_id: null,
        };
      return null;
    });
    const w = mount(RenderDayCard, {
      props: {
        template: 'fest-conference-all-story',
        match: MATCH,
        side: 'home',
      },
    });
    await flushPromises();
    const standings = new URL(
      apiRequest.mock.calls
        .map(([u]) => u)
        .find(u => u.includes('conference-standings'))
    );
    expect(standings.searchParams.get('league')).toBe('homegrown');
    // Every age group: no age, no team.
    expect(standings.searchParams.has('age_group_id')).toBe(false);
    expect(w.find('[data-testid="fc-title"]').text()).toBe(
      'All ages HG Conferences'
    );
    expect(w.find('[data-testid="fc-row"][data-ours="true"]').text()).toContain(
      'Northeast'
    );
    expect(w.emitted('render-state').at(-1)).toEqual(['ready']);
  });
});
