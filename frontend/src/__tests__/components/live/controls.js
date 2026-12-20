/** Mounts the live scorer's controls and presses them, for the specs here. */
import { vi } from 'vitest';
import { config, flushPromises, mount } from '@vue/test-utils';
import LiveAdminControls from '@/components/live/LiveAdminControls.vue';

// Dialogs draw in place. What is inside is replaced on every change, so look
// an element up each time.
config.global.stubs = { teleport: true };

export const HOME = 19;
export const AWAY = 2;
export const matchState = {
  home_team_id: HOME,
  away_team_id: AWAY,
  home_team_name: 'IFA',
  away_team_name: 'Achilles FC',
  home_score: 0,
  away_score: 0,
  age_group_name: 'U15',
  half_duration: 45,
  kickoff_time: null,
};

export const LineupManagerStub = {
  name: 'LineupManager',
  props: ['teamId', 'roster', 'initialLineup', 'saving'],
  emits: ['save'],
  template: '<div data-testid="lineup-editor" />',
};

export const mountControls = ({ squad = [], match = {}, ...props } = {}) => {
  const w = mount(LiveAdminControls, {
    props: {
      matchState: { ...matchState, ...match },
      matchPeriod: '1st Half',
      fetchRosters: vi.fn().mockResolvedValue({ home: squad, away: [] }),
      fetchLineups: vi.fn().mockResolvedValue(undefined),
      saveLineup: vi.fn().mockResolvedValue({ success: true }),
      postSubstitution: vi.fn().mockResolvedValue({ success: true }),
      postPositionChange: vi.fn().mockResolvedValue({ success: true }),
      ...props,
    },
    global: { stubs: { LineupManager: LineupManagerStub, teleport: true } },
  });
  const get = id => w.find(`[data-testid="${id}"]`);
  return {
    w,
    get,
    has: id => get(id).exists(),
    off: id => get(id).attributes('disabled') !== undefined,
    tap: async id => {
      await get(id).trigger('click');
      await flushPromises();
    },
    fill: async (selector, value) => {
      await w.find(selector).setValue(String(value));
      await flushPromises();
    },
    options: selector =>
      w
        .find(selector)
        .findAll('option')
        .map(o => o.text()),
    sent: event => w.emitted(event)?.map(([payload]) => payload),
  };
};
