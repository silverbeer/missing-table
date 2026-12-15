/**
 * TournamentMotdBanner — both teams' stats panel and tidied copy (SB-1943).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));

import TournamentMotdBanner from '@/components/TournamentMotdBanner.vue';

const conf = over => ({
  kind: 'pathway',
  competition: 'League',
  division: { id: 1, name: 'Homegrown Southeast (Pro Player Pathway)' },
  position: 1,
  table_size: 8,
  wins: 5,
  draws: 1,
  losses: 1,
  ppg: 2.2857,
  no_results: false,
  ...over,
});
const form = results =>
  results.map((result, i) => ({ match_id: i + 1, result, score: '1-0' }));

const matchup = () => ({
  home: {
    dossier: {
      conferences: [
        {
          kind: 'league',
          division: { id: 9, name: 'Homegrown Frontier' },
          no_results: true,
          played: 0,
        },
        conf(),
      ],
      form: form(['W', 'W', 'W', 'W', 'D']),
    },
  },
  away: {
    dossier: {
      conferences: [
        conf({
          division: { id: 2, name: 'Homegrown Northeast (Pro Player Pathway)' },
          position: 3,
          table_size: 7,
          wins: 2,
          draws: 1,
          losses: 2,
          ppg: 1.4,
        }),
      ],
      form: form(['W', 'L', 'W', 'L', 'W']),
    },
  },
});

const pick = () => ({
  match_date: '2026-12-02',
  stage: 'pro_player_pathway',
  stage_label: 'Pro Player Pathway',
  blurb:
    'Pro Player Pathway MOTD: Southeast (Pro Player Pathway) leader Charlotte FC meets Northeast (Pro Player Pathway) #3 New England Revolution',
  reasons: [
    {
      text: 'Cross-conference: Homegrown Southeast (Pro Player Pathway) meets Homegrown Northeast (Pro Player Pathway)',
    },
    {
      text: 'Charlotte FC: 1st of 8 in Homegrown Southeast (Pro Player Pathway), 2.29 PPG over 7 games',
    },
    { text: 'U17 Pro Player Pathway' },
    { text: "Charlotte FC's last 5 results: L W D W W" },
  ],
  match: {
    id: 11420,
    home_team: { id: 1, name: 'Charlotte FC' },
    away_team: { id: 2, name: 'New England Revolution' },
    age_group: { id: 5, name: 'U17' },
    match_status: 'scheduled',
  },
});

const open = async w => {
  await w.find('[data-testid="motd-disclosure"]').trigger('click');
  await flushPromises();
};

describe('TournamentMotdBanner — stats panel', () => {
  beforeEach(() => apiRequest.mockReset());

  it('does not fetch until opened', () => {
    mount(TournamentMotdBanner, { props: { pick: pick() } });
    expect(apiRequest).not.toHaveBeenCalled();
  });

  it('shows both teams: place, record, pts/game and last 5', async () => {
    apiRequest.mockResolvedValue(matchup());
    const w = mount(TournamentMotdBanner, { props: { pick: pick() } });
    await open(w);
    expect(apiRequest).toHaveBeenCalledWith(
      expect.stringContaining('/api/matches/11420/matchup')
    );
    const home = w.find('[data-testid="motd-tape-home"]').text();
    const away = w.find('[data-testid="motd-tape-away"]').text();
    // The pathway table, not the empty league row; short conference name.
    expect(home).toContain('1st of 8 · Southeast');
    expect(home).toContain('5-1-1 · 2.29 pts/match');
    expect(away).toContain('3rd of 7 · Northeast');
    expect(away).toContain('1.40 pts/match');
    // Both teams get a form strip, oldest to newest.
    const strips = w.findAll('[data-testid="scouting-form"]');
    expect(strips).toHaveLength(2);
    expect(strips[0].text().replace(/\s/g, '')).toBe('DWWWW');
    expect(w.find('[data-testid="motd-tape-headline"]').text()).toBe(
      'Both top 3 in their conference'
    );
  });

  it('drops the stage repeats and the lines the panel already shows', async () => {
    apiRequest.mockResolvedValue(matchup());
    const w = mount(TournamentMotdBanner, { props: { pick: pick() } });
    await open(w);
    expect(w.find('[data-testid="motd-blurb"]').text()).toBe(
      'Southeast leader Charlotte FC meets Northeast #3 New England Revolution'
    );
    const reasons = w
      .findAll('[data-testid="motd-reason"]')
      .map(r => r.text().replace('▸', '').trim());
    expect(reasons).toEqual([
      'Cross-conference: Homegrown Southeast meets Homegrown Northeast',
    ]);
    expect(w.text()).not.toContain('(Pro Player Pathway)');
  });

  it('keeps the reasons and draws no panel when the matchup has an error', async () => {
    apiRequest.mockResolvedValue({
      error: { kind: 'unavailable', message: 'x' },
    });
    const w = mount(TournamentMotdBanner, { props: { pick: pick() } });
    await open(w);
    expect(w.find('[data-testid="motd-tape"]').exists()).toBe(false);
    const reasons = w.findAll('[data-testid="motd-reason"]');
    // Slot-only reason still goes; place and form lines stay without a panel.
    expect(reasons).toHaveLength(3);
  });

  it('shows a dash, never 0, for a team with no table', async () => {
    const m = matchup();
    m.away.dossier.conferences = [];
    m.away.dossier.form = [];
    apiRequest.mockResolvedValue(m);
    const w = mount(TournamentMotdBanner, { props: { pick: pick() } });
    await open(w);
    const away = w.find('[data-testid="motd-tape-away"]').text();
    expect(away).toContain('— not in a table');
    expect(away).not.toMatch(/\b0\b/);
    expect(w.find('[data-testid="motd-tape-headline"]').exists()).toBe(false);
  });
});
