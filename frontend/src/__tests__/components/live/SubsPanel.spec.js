/**
 * SubsPanel.vue — live subs and position changes (SB-2119), as the Android
 * scorer's sub mode does them.
 *
 *  (a) tap a slot, pick a bench player: the sub is staged and listed
 *  (b) Confirm posts OnPitch.net in order — subs, then moves
 *  (c) a refused post (409, sent-off player) shows its message
 *  (d) a sent-off slot is drawn "Sent off", is not tappable, and the team
 *      says how many are on the pitch; a sent-off player is not on the bench
 *  (e) Cancel posts nothing; swapping back nets to nothing
 *  (f) the player who made way can stay on elsewhere: that slot's player goes
 *      off instead, still as one sub (SB-2201)
 *  (g) a player can move into a slot a sending-off emptied (SB-2201)
 */
import { describe, it, expect, vi } from 'vitest';
import { config, flushPromises, mount } from '@vue/test-utils';
import SubsPanel from '@/components/live/SubsPanel.vue';

config.global.stubs = { teleport: true };

const IFA = 19;
// 3-5-2 slot order, trimmed: GK, RCB, RWB.
const order = ['GK', 'LCB', 'CB', 'RCB', 'LWB', 'RWB'];
const roster = [
  { id: 1, jersey_number: 1, display_name: 'Keeper' },
  { id: 32, jersey_number: 32, display_name: 'Declan M' },
  { id: 34, jersey_number: 34, display_name: 'Leo B' },
  { id: 35, jersey_number: 35, display_name: 'Sam T' },
  { id: 17, jersey_number: 17, display_name: 'Benjamin S' },
];
const team = (over = {}) => ({
  id: IFA,
  name: 'IFA',
  order,
  pitch: { GK: 1, RCB: 34, RWB: 32 },
  vacated: {},
  roster,
  sentOff: new Set(),
  ...over,
});

const mountPanel = (props = {}) =>
  mount(SubsPanel, {
    props: {
      teams: [team()],
      postSubstitution: vi.fn().mockResolvedValue({ success: true }),
      postPositionChange: vi.fn().mockResolvedValue({ success: true }),
      ...props,
    },
  });

async function stageSubAndSwap(w) {
  await w.find('[data-testid="slot-RWB"]').trigger('click');
  await w.find('[data-testid="bench-35"]').trigger('click');
  await w.find('[data-testid="slot-RWB"]').trigger('click');
  await w.find('[data-testid="swap-RCB"]').trigger('click');
}

describe('SubsPanel (SB-2119)', () => {
  it('stages a sub from the bench and lists it', async () => {
    const w = mountPanel();
    await w.find('[data-testid="slot-RWB"]').trigger('click');
    const picker = w.find('[data-testid="slot-picker"]');
    expect(picker.text()).toContain('ON for #32 Declan M (RWB)');
    // On the pitch already: not on the bench.
    expect(picker.find('[data-testid="bench-34"]').exists()).toBe(false);
    await picker.find('[data-testid="bench-35"]').trigger('click');
    expect(w.find('[data-testid="staged"]').text()).toBe(
      '#35 Sam T ON for #32 Declan M'
    );
    expect(w.find('[data-testid="slot-RWB"]').text()).toContain('off #32');
  });

  it('confirms the sub, then the moves, in order', async () => {
    const calls = [];
    const postSubstitution = vi.fn(async (...a) => {
      calls.push(['sub', ...a]);
      return { success: true };
    });
    const postPositionChange = vi.fn(async (...a) => {
      calls.push(['move', ...a]);
      return { success: true };
    });
    const w = mountPanel({ postSubstitution, postPositionChange });
    await stageSubAndSwap(w);
    expect(w.findAll('[data-testid="staged"] li').map(li => li.text())).toEqual(
      ['#35 Sam T ON for #32 Declan M', '#35 Sam T → RCB', '#34 Leo B → RWB']
    );
    await w.find('[data-testid="confirm-subs"]').trigger('click');
    await flushPromises();
    expect(calls).toEqual([
      ['sub', IFA, 32, 35],
      ['move', IFA, 35, 'RCB'],
      ['move', IFA, 34, 'RWB'],
    ]);
    expect(w.emitted('done')[0]).toEqual([3]);
  });

  it('shows the refusal message and stops', async () => {
    const postSubstitution = vi.fn().mockResolvedValue({
      success: false,
      status: 409,
      error: '#32 Declan M was sent off and cannot be substituted',
    });
    const postPositionChange = vi.fn();
    const w = mountPanel({ postSubstitution, postPositionChange });
    await stageSubAndSwap(w);
    await w.find('[data-testid="confirm-subs"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="subs-error"]').text()).toBe(
      '#32 Declan M was sent off and cannot be substituted'
    );
    expect(postPositionChange).not.toHaveBeenCalled();
    expect(w.emitted('done')).toBeUndefined();
    // Nothing was recorded, so the staged changes are kept to fix and retry.
    expect(w.findAll('[data-testid="staged"] li')).toHaveLength(3);
  });

  it('draws a sent-off slot red and untappable, and plays short', async () => {
    const w = mountPanel({
      teams: [
        team({
          pitch: { GK: 1, RCB: 34 },
          vacated: { RWB: 32 },
          sentOff: new Set([32]),
        }),
      ],
    });
    const slot = w.find('[data-testid="slot-RWB"]');
    expect(slot.element.tagName).not.toBe('BUTTON');
    expect(slot.attributes('data-state')).toBe('sent-off');
    expect(slot.text()).toContain('Sent off');
    await slot.trigger('click');
    expect(w.find('[data-testid="slot-picker"]').exists()).toBe(false);
    expect(w.find('[data-testid="short-handed"]').text()).toContain(
      '2 on the pitch — sent off: #32 Declan M'
    );

    await w.find('[data-testid="slot-RCB"]').trigger('click');
    const picker = w.find('[data-testid="slot-picker"]');
    expect(picker.find('[data-testid="bench-32"]').exists()).toBe(false);
    expect(picker.find('[data-testid="bench-35"]').exists()).toBe(true);
    // Nobody to swap into an empty slot.
  });

  describe('the player who made way stays on (SB-2201)', () => {
    const tap = (w, id) => w.find(`[data-testid="${id}"]`).trigger('click');

    it('Sam on at RCB, Leo to RWB, Declan off: one sub and two moves', async () => {
      const w = mountPanel();
      await tap(w, 'slot-RCB');
      await tap(w, 'bench-35');
      expect(w.find('[data-testid="stays-on"]').text()).toContain(
        '#34 Leo B goes off'
      );

      await tap(w, 'stay-RWB');
      expect(
        w.findAll('[data-testid="staged"] li').map(li => li.text())
      ).toEqual([
        '#35 Sam T ON for #32 Declan M',
        '#35 Sam T → RCB',
        '#34 Leo B → RWB',
      ]);
      // Now Declan is the one going off, and he could stay on too.
      expect(w.find('[data-testid="stays-on"]').text()).toContain(
        '#32 Declan M goes off'
      );

      await tap(w, 'confirm-subs');
      await flushPromises();
      expect(w.props('postSubstitution').mock.calls).toEqual([[IFA, 32, 35]]);
      expect(w.props('postPositionChange').mock.calls).toEqual([
        [IFA, 35, 'RCB'],
        [IFA, 34, 'RWB'],
      ]);
    });

    it('a plain sub needs no answer', async () => {
      const w = mountPanel();
      await tap(w, 'slot-RCB');
      await tap(w, 'bench-35');
      await tap(w, 'confirm-subs');
      await flushPromises();
      expect(w.props('postSubstitution').mock.calls).toEqual([[IFA, 34, 35]]);
      expect(w.props('postPositionChange')).not.toHaveBeenCalled();
    });

    it('undo goes back to the plain sub', async () => {
      const w = mountPanel();
      await tap(w, 'slot-RCB');
      await tap(w, 'bench-35');
      await tap(w, 'stay-RWB');
      await tap(w, 'undo-last');
      expect(w.find('[data-testid="staged"]').text()).toBe(
        '#35 Sam T ON for #34 Leo B'
      );
    });

    it('asks nothing before a sub, and never offers an empty slot', async () => {
      const w = mountPanel({
        teams: [
          team({
            pitch: { GK: 1, RCB: 34 },
            vacated: { RWB: 32 },
            sentOff: new Set([32]),
          }),
        ],
      });
      expect(w.find('[data-testid="stays-on"]').exists()).toBe(false);
      await tap(w, 'slot-RCB');
      await tap(w, 'bench-35');
      expect(w.find('[data-testid="stay-GK"]').exists()).toBe(true);
      expect(w.find('[data-testid="stay-RWB"]').exists()).toBe(false);
    });
  });

  it('keeper sent off: a keeper comes on, then goes in goal, still one short', async () => {
    const w = mountPanel({
      teams: [
        team({
          pitch: { RCB: 34, RWB: 32 },
          vacated: { GK: 1 },
          sentOff: new Set([1]),
        }),
      ],
    });
    const tap = id => w.find(`[data-testid="${id}"]`).trigger('click');
    await tap('slot-RCB');
    await tap('bench-17');
    await tap('slot-RCB');
    expect(w.find('[data-testid="swap-GK"]').text()).toContain('empty');
    await tap('swap-GK');

    expect(w.find('[data-testid="slot-GK"]').text()).toContain('#17');
    // The gap is now where he came from.
    expect(w.find('[data-testid="slot-RCB"]').attributes('data-state')).toBe(
      'sent-off'
    );
    expect(w.find('[data-testid="short-handed"]').text()).toContain(
      '2 on the pitch — sent off: #1 Keeper'
    );
    await tap('confirm-subs');
    await flushPromises();
    expect(w.props('postSubstitution').mock.calls).toEqual([[IFA, 34, 17]]);
    expect(w.props('postPositionChange').mock.calls).toEqual([[IFA, 17, 'GK']]);
  });

  it('a swap and a swap back leave nothing to confirm', async () => {
    const w = mountPanel();
    for (let i = 0; i < 2; i++) {
      await w.find('[data-testid="slot-RWB"]').trigger('click');
      await w.find('[data-testid="swap-RCB"]').trigger('click');
    }
    expect(w.find('[data-testid="staged"]').exists()).toBe(false);
    expect(
      w.find('[data-testid="confirm-subs"]').attributes('disabled')
    ).toBeDefined();
  });

  it('undo takes back the last change', async () => {
    const w = mountPanel();
    await stageSubAndSwap(w);
    await w.find('[data-testid="undo-last"]').trigger('click');
    expect(w.findAll('[data-testid="staged"] li').map(li => li.text())).toEqual(
      ['#35 Sam T ON for #32 Declan M']
    );
  });

  it('cancel posts nothing', async () => {
    const w = mountPanel();
    await stageSubAndSwap(w);
    await w
      .findAll('button')
      .find(b => b.text() === 'Cancel')
      .trigger('click');
    expect(w.emitted('close')).toHaveLength(1);
    expect(w.props('postSubstitution')).not.toHaveBeenCalled();
  });

  describe('switch mode (SB-2208)', () => {
    const tap = (w, id) => w.find(`[data-testid="${id}"]`).trigger('click');
    const hint = w => w.find('[data-testid="switch-hint"]').text();

    it('two taps trade positions, and nobody goes off', async () => {
      const w = mountPanel({ mode: 'switch' });
      expect(hint(w)).toBe('Tap two players to switch them.');
      await tap(w, 'slot-RCB');
      expect(w.find('[data-testid="slot-picker"]').exists()).toBe(false);
      expect(hint(w)).toContain('#34 Leo B (RCB)');
      await tap(w, 'slot-RWB');
      expect(w.find('[data-testid="slot-RWB"]').text()).toContain('#34 Leo B');
      expect(w.find('[data-testid="stays-on"]').exists()).toBe(false);

      await tap(w, 'confirm-subs');
      await flushPromises();
      expect(w.props('postSubstitution')).not.toHaveBeenCalled();
      expect(w.props('postPositionChange').mock.calls).toEqual([
        [IFA, 32, 'RCB'],
        [IFA, 34, 'RWB'],
      ]);
    });

    it('tapping the same player again lets go', async () => {
      const w = mountPanel({ mode: 'switch' });
      await tap(w, 'slot-RCB');
      await tap(w, 'slot-RCB');
      expect(hint(w)).toBe('Tap two players to switch them.');
      expect(w.find('[data-testid="staged"]').exists()).toBe(false);
    });

    it('a slot a sending-off emptied can only be tapped second', async () => {
      const w = mountPanel({
        mode: 'switch',
        teams: [
          team({
            pitch: { RCB: 34, RWB: 32 },
            vacated: { GK: 1 },
            sentOff: new Set([1]),
          }),
        ],
      });
      await tap(w, 'slot-GK');
      expect(hint(w)).toBe('Tap two players to switch them.');
      await tap(w, 'slot-RCB');
      await tap(w, 'slot-GK');
      await tap(w, 'confirm-subs');
      await flushPromises();
      expect(w.props('postPositionChange').mock.calls).toEqual([
        [IFA, 34, 'GK'],
      ]);
    });
  });

  it('asks for a lineup when the team has none', () => {
    const w = mountPanel({ teams: [team({ pitch: null })] });
    expect(w.text()).toContain('No lineup saved for IFA');
  });
});
