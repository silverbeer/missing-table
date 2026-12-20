/**
 * Sendings-off in live scoring, and the eligibility question (SB-2118).
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises } from '@vue/test-utils';

vi.mock('@/composables/useMessages', () => ({ ask: vi.fn(), tell: vi.fn() }));
import { ask } from '@/composables/useMessages';
import { HOME, mountControls } from './controls';

const squad = [
  { id: 365, jersey_number: 32, display_name: 'Declan M' },
  { id: 363, jersey_number: 8, display_name: 'Benjamin S' },
];
const yellow = { event_type: 'yellow_card', player_id: 365, is_deleted: false };
const red = { event_type: 'red_card', player_id: 365, is_deleted: false };

beforeEach(() => ask.mockReset());

describe('a player sent off', () => {
  it.each([
    ['add-goal', '#goal-scorer'],
    ['add-card', '#card-player'],
  ])('is not offered after %s', async (button, list) => {
    const c = mountControls({ squad, events: [yellow, { ...yellow }, red] });
    await c.tap(button);
    await c.tap(`team-${HOME}`);
    expect(c.options(list).join()).toContain('Benjamin S');
    expect(c.options(list).join()).not.toContain('Declan M');
  });

  it('is named under the buttons', async () => {
    const c = mountControls({
      events: [
        { ...red, id: 2, player_name: 'Declan M' },
        { ...red, id: 1, player_id: null, player_name: 'Trialist' },
        { ...red, id: 3, player_name: 'Sam', is_deleted: true },
      ],
    });
    expect(c.get('sent-off').text()).toContain('Sent off: Trialist, Declan M');
  });
});

it('warns that a second yellow sends the player off', async () => {
  const c = mountControls({ squad, events: [yellow] });
  await c.tap('add-card');
  await c.tap(`team-${HOME}`);
  expect(c.has('second-yellow-warning')).toBe(false);
  await c.fill('#card-player', 365);
  expect(c.get('second-yellow-warning').text()).toContain(
    '#32 Declan M will be sent off (the red is recorded automatically)'
  );
  await c.tap('red_card');
  expect(c.has('second-yellow-warning')).toBe(false);
});

describe('eligibility, when a lineup is saved', () => {
  const positions = [
    { position: 'ST', player_id: 365 },
    { position: 'CM', player_id: 363 },
  ];
  const risk = {
    previous_match: { opponent: 'ALBION', match_date: '2026-12-11' },
    players: [{ player_id: 365, player_name: 'Declan M', jersey_number: 32 }],
  };
  const save = async props => {
    const c = mountControls({
      squad,
      matchPeriod: 'Not Started',
      fetchSuspensionRisk: vi.fn().mockResolvedValue(risk),
      ...props,
    });
    await c.tap('lineup-toggle');
    c.w
      .findComponent({ name: 'LineupManager' })
      .vm.$emit('save', { formation_name: '4-3-3', positions });
    await flushPromises();
    return c.w.props();
  };

  it('"Not eligible" leaves the player out', async () => {
    ask.mockResolvedValue(false);
    const props = await save();
    expect(props.fetchSuspensionRisk).toHaveBeenCalledWith(HOME);
    expect(ask.mock.calls[0][0]).toMatchObject({
      message: expect.stringContaining(
        '#32 Declan M was sent off last match (vs ALBION, 2026-12-11)'
      ),
      confirmText: 'Eligible',
      cancelText: 'Not eligible',
    });
    expect(props.saveLineup).toHaveBeenCalledWith(HOME, '4-3-3', [
      positions[1],
    ]);
  });

  it('"Eligible" keeps the player', async () => {
    ask.mockResolvedValue(true);
    const { saveLineup } = await save();
    expect(saveLineup).toHaveBeenCalledWith(HOME, '4-3-3', positions);
  });

  it('asks nothing after kick-off, or when nobody is flagged', async () => {
    const started = await save({
      match: { kickoff_time: '2026-12-12T15:00:00Z' },
    });
    expect(started.fetchSuspensionRisk).not.toHaveBeenCalled();
    await save({ fetchSuspensionRisk: vi.fn().mockResolvedValue(null) });
    expect(ask).not.toHaveBeenCalled();
  });
});
