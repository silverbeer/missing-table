/**
 * LiveAdminControls.vue — sendings-off and the eligibility question (SB-2118).
 *
 *  (a) a sent-off player is not offered as scorer, assister or card recipient
 *  (b) a second yellow warns that it sends the player off; no red is posted
 *  (c) sent-off players are listed under the Goal / Card buttons
 *  (d) saving a lineup before kickoff asks about last match's reds, and
 *      "Not eligible" drops the player from what is saved
 *  (e) after kickoff, or with nothing flagged, nothing is asked
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import LiveAdminControls from '@/components/live/LiveAdminControls.vue';

vi.mock('@/components/live/LineupManager.vue', () => ({
  default: { template: '<div />' },
}));

const IFA = 19;
const matchState = {
  home_team_id: IFA,
  away_team_id: 2,
  home_team_name: 'IFA',
  away_team_name: 'Achilles FC',
  home_score: 0,
  away_score: 0,
  age_group_name: 'U15',
  half_duration: 30,
  kickoff_time: null,
};
const roster = [
  { id: 365, jersey_number: 32, display_name: 'Declan M' },
  { id: 363, jersey_number: 8, display_name: 'Benjamin S' },
];
const yellow = { event_type: 'yellow_card', player_id: 365, is_deleted: false };
const red = { event_type: 'red_card', player_id: 365, is_deleted: false };

const mountControls = (props = {}) => {
  const w = mount(LiveAdminControls, {
    props: {
      matchState,
      matchPeriod: '1st Half',
      fetchRosters: vi.fn().mockResolvedValue({ home: [], away: [] }),
      fetchLineups: vi.fn().mockResolvedValue(undefined),
      saveLineup: vi.fn().mockResolvedValue({ success: true }),
      homeLineup: null,
      awayLineup: null,
      sportType: 'soccer',
      events: [],
      ...props,
    },
  });
  w.vm.homeRoster = roster;
  w.vm.rostersLoaded = true;
  return w;
};

afterEach(() => vi.restoreAllMocks());

describe('LiveAdminControls sendings-off (SB-2118)', () => {
  it('leaves a sent-off player out of every picker', async () => {
    const w = mountControls({ events: [yellow, { ...yellow }, red] });
    w.vm.goalTeamId = IFA;
    w.vm.cardTeamId = IFA;
    await w.vm.$nextTick();
    expect(w.vm.currentTeamRoster.map(p => p.id)).toEqual([363]);
    expect(w.vm.cardTeamRoster.map(p => p.id)).toEqual([363]);
  });

  it('warns that a second yellow sends the player off', async () => {
    const w = mountControls({ events: [yellow] });
    w.vm.showCardModal = true;
    w.vm.cardTeamId = IFA;
    w.vm.selectedCardType = 'yellow_card';
    w.vm.cardPlayerId = 365;
    await w.vm.$nextTick();
    expect(w.find('[data-testid="second-yellow-warning"]').text()).toContain(
      'will be sent off (the red is recorded automatically)'
    );
    w.vm.selectedCardType = 'red_card';
    await w.vm.$nextTick();
    expect(w.find('[data-testid="second-yellow-warning"]').exists()).toBe(
      false
    );
  });

  it('lists who has been sent off', async () => {
    const w = mountControls({ events: [red] });
    await w.vm.$nextTick();
    expect(w.find('[data-testid="sent-off"]').text()).toContain('Declan M');
  });

  it('asks before kickoff, and "Not eligible" drops the player', async () => {
    const saveLineup = vi.fn().mockResolvedValue({ success: true });
    const fetchSuspensionRisk = vi.fn().mockResolvedValue({
      previous_match: {
        opponent: 'ALBION SC Los Angeles',
        match_date: '2026-12-11',
      },
      players: [{ player_id: 365, player_name: 'Declan M', jersey_number: 32 }],
    });
    const ask = vi.spyOn(window, 'confirm').mockReturnValue(false);
    const w = mountControls({
      saveLineup,
      fetchSuspensionRisk,
      matchPeriod: 'Pre-Match',
    });
    const positions = [
      { position: 'ST', player_id: 365 },
      { position: 'CM', player_id: 363 },
    ];
    await w.vm.handleSaveLineup(IFA, { formation_name: '4-3-3', positions });
    await flushPromises();
    expect(fetchSuspensionRisk).toHaveBeenCalledWith(IFA);
    expect(ask.mock.calls[0][0]).toContain(
      '#32 Declan M was sent off last match'
    );
    expect(saveLineup).toHaveBeenCalledWith(IFA, '4-3-3', [
      { position: 'CM', player_id: 363 },
    ]);
  });

  it('"Eligible" keeps him', async () => {
    const saveLineup = vi.fn().mockResolvedValue({ success: true });
    const fetchSuspensionRisk = vi.fn().mockResolvedValue({
      previous_match: null,
      players: [{ player_id: 365, jersey_number: 32 }],
    });
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    const w = mountControls({ saveLineup, fetchSuspensionRisk });
    const positions = [{ position: 'ST', player_id: 365 }];
    await w.vm.handleSaveLineup(IFA, { formation_name: '4-3-3', positions });
    expect(saveLineup).toHaveBeenCalledWith(IFA, '4-3-3', positions);
  });

  it('asks nothing after kickoff, or when nobody is flagged', async () => {
    const ask = vi.spyOn(window, 'confirm');
    const started = mountControls({
      matchState: { ...matchState, kickoff_time: '2026-12-12T15:00:00Z' },
      fetchSuspensionRisk: vi.fn(),
    });
    await started.vm.handleSaveLineup(IFA, {
      formation_name: 'x',
      positions: [],
    });
    expect(started.props('fetchSuspensionRisk')).not.toHaveBeenCalled();

    const none = mountControls({
      fetchSuspensionRisk: vi.fn().mockResolvedValue(null),
    });
    await none.vm.handleSaveLineup(IFA, {
      formation_name: 'x',
      positions: [{ position: 'ST', player_id: 365 }],
    });
    expect(ask).not.toHaveBeenCalled();
  });
});
