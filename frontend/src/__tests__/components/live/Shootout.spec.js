/**
 * Live penalty shootout (SB-2127): Go to Pens at full time, the scorer's
 * kick panel, and the tally everyone sees.
 */

import { describe, it, expect, vi } from 'vitest';
import { config, flushPromises, mount } from '@vue/test-utils';
import LiveAdminControls from '@/components/live/LiveAdminControls.vue';
import ShootoutPanel from '@/components/live/ShootoutPanel.vue';
import ShootoutTally from '@/components/live/ShootoutTally.vue';
import {
  inSuddenDeath,
  shootoutLeader,
  shootoutRows,
  shootoutScore,
  shootoutWinner,
} from '@/utils/shootout';

config.global.stubs = { teleport: true };

vi.mock('@/components/live/LineupManager.vue', () => ({
  default: { template: '<div />' },
}));

const HOME = 1;
const AWAY = 2;

const state = overrides => ({
  home_team_id: HOME,
  away_team_id: AWAY,
  home_team_name: 'IFA',
  away_team_name: 'NEFC',
  half_duration: 45,
  kickoff_time: '2026-12-12T15:00:00Z',
  second_half_start: '2026-12-12T15:55:00Z',
  home_score: 1,
  away_score: 1,
  shootout_eligible: true,
  ...overrides,
});

let nextId = 1;
const kick = (teamId, scored, extra = {}) => ({
  id: nextId++,
  event_type: 'penalty_kick',
  team_id: teamId,
  penalty_scored: scored,
  is_deleted: false,
  player_name: null,
  ...extra,
});

describe('shootout helpers', () => {
  it('splits kicks per side, in order', () => {
    const rows = shootoutRows(
      [kick(HOME, true), kick(AWAY, false), kick(HOME, false)],
      HOME,
      AWAY
    );
    expect(rows.home.map(k => k.scored)).toEqual([true, false]);
    expect(rows.away.map(k => k.scored)).toEqual([false]);
  });

  it('ignores undone kicks and other events', () => {
    const rows = shootoutRows(
      [
        kick(HOME, true, { is_deleted: true }),
        { id: 99, event_type: 'goal', team_id: HOME },
      ],
      HOME,
      AWAY
    );
    expect(rows.home).toEqual([]);
  });

  it('keeps an unrecorded kicker absent', () => {
    const rows = shootoutRows([kick(AWAY, true)], HOME, AWAY);
    expect(rows.away[0].playerName).toBeNull();
  });

  it('scores and names the leader', () => {
    const rows = shootoutRows(
      [kick(HOME, true), kick(AWAY, true), kick(HOME, true)],
      HOME,
      AWAY
    );
    expect(shootoutScore(rows)).toEqual({ home: 2, away: 1 });
    expect(shootoutLeader(rows)).toBe('home');
  });

  it('has no leader when level', () => {
    const rows = shootoutRows(
      [kick(HOME, false), kick(AWAY, false)],
      HOME,
      AWAY
    );
    expect(shootoutLeader(rows)).toBeNull();
  });
});

describe('shootoutWinner (best of N, then sudden death)', () => {
  const rowsOf = list => shootoutRows(list, HOME, AWAY);

  it('U15 best of 3, won 3-1 after five kicks', () => {
    const rows = rowsOf([
      kick(HOME, true),
      kick(AWAY, true),
      kick(HOME, true),
      kick(AWAY, false),
      kick(HOME, true),
    ]);
    expect(shootoutWinner(rows, 3)).toBe('home');
  });

  it('is not decided while the other side can catch up', () => {
    const rows = rowsOf([kick(HOME, true), kick(AWAY, false)]);
    expect(shootoutWinner(rows, 3)).toBeNull();
  });

  it('the same kicks decide best of 3 but not best of 5', () => {
    const rows = rowsOf([
      kick(HOME, true),
      kick(AWAY, false),
      kick(HOME, true),
      kick(AWAY, false),
    ]);
    expect(shootoutWinner(rows, 3)).toBe('home');
    expect(shootoutWinner(rows, 5)).toBeNull();
  });

  it('sudden death needs both sides to kick', () => {
    const level = [];
    for (let i = 0; i < 3; i++) level.push(kick(HOME, true), kick(AWAY, true));
    const rows = rowsOf([...level, kick(HOME, true)]);
    expect(inSuddenDeath(rows, 3)).toBe(true);
    expect(shootoutWinner(rows, 3)).toBeNull();
    expect(
      shootoutWinner(rowsOf([...level, kick(HOME, true), kick(AWAY, false)]), 3)
    ).toBe('home');
  });
});

describe('End Match at full time', () => {
  const open = async matchState => {
    const w = mount(LiveAdminControls, {
      props: { matchState, matchPeriod: '2nd Half' },
    });
    await w.find('[data-testid="end-match"]').trigger('click');
    return w;
  };

  it('offers pens on a level match that settles draws on penalties', async () => {
    const w = await open(state());
    await w.find('[data-testid="go-to-pens"]').trigger('click');
    expect(w.emitted('update-clock')[0]).toEqual([
      { action: 'start_shootout', best_of: 5 },
    ]);
  });

  it('lets the scorer set best of 3 (U15) before going to pens', async () => {
    const w = await open(state());
    await w.find('[data-testid="best-of-down"]').trigger('click');
    await w.find('[data-testid="best-of-down"]').trigger('click');
    expect(w.find('[data-testid="best-of-value"]').text()).toBe('Best of 3');
    await w.find('[data-testid="go-to-pens"]').trigger('click');
    expect(w.emitted('update-clock')[0]).toEqual([
      { action: 'start_shootout', best_of: 3 },
    ]);
  });

  it('still lets the scorer end it as a draw', async () => {
    const w = await open(state());
    const end = w.find('[data-testid="confirm-end-match"]');
    expect(end.text()).toBe('End as a draw');
    await end.trigger('click');
    expect(w.emitted('update-clock')[0]).toEqual(['end_match']);
  });

  it('never offers pens in league play', async () => {
    const w = await open(state({ shootout_eligible: false }));
    expect(w.find('[data-testid="go-to-pens"]').exists()).toBe(false);
    expect(w.find('[data-testid="confirm-end-match"]').text()).toBe(
      'End Match'
    );
  });

  it('never offers pens when the score is not level', async () => {
    const w = await open(state({ home_score: 2 }));
    expect(w.find('[data-testid="go-to-pens"]').exists()).toBe(false);
  });
});

describe('ShootoutPanel', () => {
  const mountPanel = (kicks = [], overrides = {}) =>
    mount(ShootoutPanel, {
      props: {
        matchState: state({
          shootout_start: '2026-12-12T16:45:00Z',
          shootout_best_of: 3,
        }),
        kicks,
        homeRoster: [{ id: 7, jersey_number: 9, display_name: 'Sam R.' }],
        awayRoster: [],
        postPenaltyKick: vi.fn().mockResolvedValue({ success: true }),
        undoLastPenaltyKick: vi.fn().mockResolvedValue({ success: true }),
        ...overrides,
      },
    });

  it('records a scored kick with the chosen kicker', async () => {
    const w = mountPanel();
    await w
      .find('[data-testid="shootout-kicker-home"]')
      .findAll('option')[1]
      .setSelected();
    await w.find('[data-testid="shootout-scored-home"]').trigger('click');
    await flushPromises();
    expect(w.props('postPenaltyKick')).toHaveBeenCalledWith(HOME, true, 7);
  });

  it('records a miss with no kicker when nobody was picked', async () => {
    const w = mountPanel();
    await w.find('[data-testid="shootout-missed-away"]').trigger('click');
    await flushPromises();
    expect(w.props('postPenaltyKick')).toHaveBeenCalledWith(AWAY, false, null);
  });

  it('offers no kicker picker for a team without a roster', () => {
    const w = mountPanel();
    expect(w.find('[data-testid="shootout-kicker-away"]').exists()).toBe(false);
  });

  it('cannot end a shootout that is not decided', () => {
    const w = mountPanel([kick(HOME, true), kick(AWAY, false)]);
    const end = w.find('[data-testid="shootout-end"]');
    expect(end.attributes('disabled')).toBeDefined();
    expect(end.text()).toBe('Not decided — keep going');
  });

  it('ends a decided shootout', async () => {
    const w = mountPanel([
      kick(HOME, true),
      kick(AWAY, true),
      kick(HOME, true),
      kick(AWAY, false),
      kick(HOME, true),
    ]);
    const end = w.find('[data-testid="shootout-end"]');
    expect(end.text()).toBe('End match — IFA win');
    await end.trigger('click');
    expect(w.emitted('end-match')).toHaveLength(1);
  });

  it('undoes the last kick', async () => {
    const w = mountPanel([kick(HOME, true)]);
    await w.find('[data-testid="shootout-undo"]').trigger('click');
    await flushPromises();
    expect(w.props('undoLastPenaltyKick')).toHaveBeenCalled();
  });

  it('backs out of pens only before the first kick', async () => {
    const w = mountPanel();
    expect(w.find('[data-testid="shootout-undo"]').exists()).toBe(false);
    await w.find('[data-testid="shootout-cancel"]').trigger('click');
    expect(w.emitted('cancel-shootout')).toHaveLength(1);
  });

  it('shows the error when a kick is refused', async () => {
    const w = mountPanel([], {
      postPenaltyKick: vi
        .fn()
        .mockResolvedValue({ success: false, error: 'Match has ended.' }),
    });
    await w.find('[data-testid="shootout-scored-home"]').trigger('click');
    await flushPromises();
    expect(w.text()).toContain('Match has ended.');
  });
});

describe('ShootoutTally', () => {
  it('shows each side’s kicks and the score', () => {
    const w = mount(ShootoutTally, {
      props: {
        matchState: state(),
        kicks: [kick(HOME, true), kick(AWAY, false), kick(HOME, false)],
      },
    });
    expect(w.find('[data-testid="shootout-score"]').text()).toBe('1–0');
    expect(
      w.find('[data-testid="shootout-row-home"]').findAll('[role="img"]')
    ).toHaveLength(2);
    expect(
      w
        .find('[data-testid="shootout-row-away"]')
        .findAll('[data-testid="kick-missed"]')
    ).toHaveLength(1);
  });

  it('shows empty slots, not misses, for kicks still to come', () => {
    const w = mount(ShootoutTally, {
      props: {
        matchState: state({ shootout_best_of: 3 }),
        kicks: [kick(HOME, true)],
      },
    });
    expect(w.find('[data-testid="shootout-format"]').text()).toContain(
      'Best of 3'
    );
    const away = w.find('[data-testid="shootout-row-away"]');
    expect(away.findAll('[data-testid="kick-slot"]')).toHaveLength(3);
    expect(away.findAll('[data-testid="kick-missed"]')).toHaveLength(0);
  });

  it('says sudden death past the best-of kicks', () => {
    const kicks = [];
    for (let i = 0; i < 4; i++) kicks.push(kick(HOME, true), kick(AWAY, true));
    const w = mount(ShootoutTally, {
      props: { matchState: state({ shootout_best_of: 3 }), kicks },
    });
    expect(w.find('[data-testid="shootout-format"]').text()).toContain(
      'Sudden death'
    );
  });
});
