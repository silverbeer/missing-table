/**
 * TournamentLeagueToggle.vue — All · Homegrown · Academy (SB-1870).
 *
 * Offered only when the server lists leagues; a count is shown only when
 * there is one.
 */

import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import TournamentLeagueToggle from '@/components/TournamentLeagueToggle.vue';

const LEAGUES = [
  { league: 'Academy', match_count: 18, team_count: 40 },
  { league: 'Homegrown', match_count: 24, team_count: 60 },
];

const options = w => w.findAll('[data-testid="league-option"]');

describe('TournamentLeagueToggle', () => {
  it('lists All, Homegrown, Academy in that order with counts', () => {
    const w = mount(TournamentLeagueToggle, {
      props: { leagues: LEAGUES, allCount: 40 },
    });
    expect(options(w).map(o => o.text())).toEqual([
      'All40',
      'Homegrown24',
      'Academy18',
    ]);
    expect(options(w)[0].attributes('aria-pressed')).toBe('true');
    expect(options(w)[1].attributes('aria-label')).toBe(
      'Homegrown, 24 matches'
    );
  });

  it('emits the league, and null for All', async () => {
    const w = mount(TournamentLeagueToggle, {
      props: { leagues: LEAGUES, selected: 'Academy' },
    });
    expect(w.find('[data-league="academy"]').attributes('aria-pressed')).toBe(
      'true'
    );
    await w.find('[data-league="homegrown"]').trigger('click');
    await w.find('[data-league="all"]').trigger('click');
    expect(w.emitted('update:league')).toEqual([['Homegrown'], [null]]);
  });

  it('shows no number when a count is unknown', () => {
    const w = mount(TournamentLeagueToggle, {
      props: { leagues: [{ league: 'Homegrown', match_count: null }] },
    });
    expect(options(w).map(o => o.text())).toEqual(['All', 'Homegrown']);
  });

  it('renders nothing when the server lists no leagues', () => {
    for (const leagues of [null, []]) {
      const w = mount(TournamentLeagueToggle, { props: { leagues } });
      expect(w.find('[data-testid="tournament-league-toggle"]').exists()).toBe(
        false
      );
    }
  });

  it('drops a league no team is placed in, and hides when none is', () => {
    const one = mount(TournamentLeagueToggle, {
      props: {
        leagues: [
          { league: 'Homegrown', match_count: 0, team_count: 0 },
          { league: 'Academy', match_count: 18, team_count: 40 },
        ],
      },
    });
    expect(options(one).map(o => o.attributes('data-league'))).toEqual([
      'all',
      'academy',
    ]);
    const none = mount(TournamentLeagueToggle, {
      props: {
        leagues: [
          { league: 'Homegrown', match_count: 0, team_count: 0 },
          { league: 'Academy', match_count: 0, team_count: 0 },
        ],
      },
    });
    expect(none.find('[data-testid="tournament-league-toggle"]').exists()).toBe(
      false
    );
  });
});
