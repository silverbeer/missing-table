/**
 * LiveAdminControls.vue — subs and the kickoff XI (SB-2119).
 *
 *  (a) Subs sits beside + Goal / + Card, and stays at halftime
 *  (b) the sub panel's pitch is the kickoff XI with the match's subs and
 *      sendings-off replayed (pitch_events, else the recent events)
 *  (c) the assist picker offers only who is on the pitch, once a lineup exists
 *  (d) the lineup is editable before kickoff; after it the kickoff XI shows
 *      first, and editing it warns like Android's Starting XI tab
 */
import { describe, it, expect, vi } from 'vitest';
import { flushPromises } from '@vue/test-utils';
import { mountControls as mountWith } from './controls';

const IFA = 19;
const kickoff_time = '2026-12-12T15:00:00Z';
const roster = [
  { id: 1, jersey_number: 1, display_name: 'Keeper' },
  { id: 32, jersey_number: 32, display_name: 'Declan M' },
  { id: 34, jersey_number: 34, display_name: 'Leo B' },
  { id: 35, jersey_number: 35, display_name: 'Sam T' },
];
const homeLineup = {
  formation_name: '3-5-2',
  positions: [
    { position: 'RWB', player_id: 32 },
    { position: 'GK', player_id: 1 },
    { position: 'RCB', player_id: 34 },
  ],
};

const mountControls = (props = {}) =>
  mountWith({
    squad: roster,
    match: { kickoff_time },
    homeLineup,
    pitchEvents: [],
    ...props,
  }).w;

describe('LiveAdminControls subs (SB-2119)', () => {
  it('offers Subs in both halves and at halftime, not before kickoff', () => {
    for (const period of ['1st Half', '2nd Half', 'Halftime']) {
      const w = mountControls({ matchPeriod: period });
      expect(w.find('[data-testid="open-subs"]').exists()).toBe(true);
      expect(w.find('[data-testid="add-goal"]').exists()).toBe(
        period !== 'Halftime'
      );
    }
    const before = mountControls({ matchPeriod: 'Not Started' });
    expect(before.find('[data-testid="open-subs"]').exists()).toBe(false);
  });

  it('opens on the current XI: kickoff lineup with subs and sendings-off', async () => {
    const pitchEvents = [
      {
        id: 5,
        event_type: 'substitution',
        team_id: IFA,
        player_id: 35,
        player_out_id: 32,
      },
      { id: 6, event_type: 'red_card', team_id: IFA, player_id: 34 },
    ];
    const w = mountControls({ pitchEvents });
    await w.find('[data-testid="open-subs"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="slot-RWB"]').text()).toContain('#35 Sam T');
    const rcb = w.find('[data-testid="slot-RCB"]');
    expect(rcb.attributes('data-state')).toBe('sent-off');
    expect(w.find('[data-testid="short-handed"]').text()).toContain(
      '2 on the pitch'
    );
  });

  it('falls back to the recent events with no pitch list', async () => {
    const events = [
      { id: 6, event_type: 'red_card', team_id: IFA, player_id: 32 },
    ];
    const w = mountControls({ pitchEvents: null, events });
    await w.find('[data-testid="open-subs"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="slot-RWB"]').attributes('data-state')).toBe(
      'sent-off'
    );
  });

  it('confirm posts through the props, sub first', async () => {
    const postSubstitution = vi.fn().mockResolvedValue({ success: true });
    const postPositionChange = vi.fn().mockResolvedValue({ success: true });
    const w = mountControls({ postSubstitution, postPositionChange });
    await w.find('[data-testid="open-subs"]').trigger('click');
    await flushPromises();
    await w.find('[data-testid="slot-RWB"]').trigger('click');
    await w.find('[data-testid="bench-35"]').trigger('click');
    await w.find('[data-testid="slot-RWB"]').trigger('click');
    await w.find('[data-testid="swap-RCB"]').trigger('click');
    await w.find('[data-testid="confirm-subs"]').trigger('click');
    await flushPromises();
    expect(postSubstitution).toHaveBeenCalledWith(IFA, 32, 35);
    expect(postPositionChange.mock.calls).toEqual([
      [IFA, 35, 'RCB'],
      [IFA, 34, 'RWB'],
    ]);
    expect(postSubstitution.mock.invocationCallOrder[0]).toBeLessThan(
      postPositionChange.mock.invocationCallOrder[0]
    );
    expect(w.find('[data-testid="subs-panel"]').exists()).toBe(false);
  });

  it('Switch trades two positions and makes no sub (SB-2208)', async () => {
    const w = mountControls({ matchPeriod: 'Halftime' });
    await w.find('[data-testid="open-switch"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="subs-panel"] h3').text()).toBe(
      'Switch positions'
    );
    await w.find('[data-testid="slot-RCB"]').trigger('click');
    await w.find('[data-testid="slot-RWB"]').trigger('click');
    await w.find('[data-testid="confirm-subs"]').trigger('click');
    await flushPromises();
    expect(w.props('postSubstitution')).not.toHaveBeenCalled();
    expect(w.props('postPositionChange').mock.calls).toEqual([
      [IFA, 32, 'RCB'],
      [IFA, 34, 'RWB'],
    ]);
    expect(w.find('[data-testid="subs-panel"]').exists()).toBe(false);

    await w.find('[data-testid="open-subs"]').trigger('click');
    expect(w.find('[data-testid="subs-panel"] h3').text()).toBe('Subs');
  });

  const assists = async props => {
    const w = mountControls(props);
    await w.find('[data-testid="add-goal"]').trigger('click');
    await flushPromises();
    await w.find(`[data-testid="team-${IFA}"]`).trigger('click');
    await w.find('#goal-scorer').setValue('34');
    return w.findAll('#goal-assist option').map(o => o.text());
  };

  it('offers only players on the pitch as the assist', async () => {
    const pitchEvents = [
      {
        id: 5,
        event_type: 'substitution',
        team_id: IFA,
        player_id: 35,
        player_out_id: 32,
      },
    ];
    expect(await assists({ pitchEvents })).toEqual([
      'No assist',
      '#1 Keeper',
      '#35 Sam T',
    ]);
  });

  it('offers the whole roster as the assist with no lineup', async () => {
    expect(await assists({ homeLineup: null })).toEqual([
      'No assist',
      '#1 Keeper',
      '#32 Declan M',
      '#35 Sam T',
    ]);
  });
});

describe('LiveAdminControls kickoff XI (SB-2119)', () => {
  async function openLineup(w) {
    await w.find('[data-testid="lineup-toggle"]').trigger('click');
    await flushPromises();
  }

  it('is editable before kickoff', async () => {
    const w = mountControls({
      matchPeriod: 'Not Started',
      match: {},
    });
    await openLineup(w);
    expect(w.find('[data-testid="lineup-editor"]').exists()).toBe(true);
    expect(w.find('[data-testid="kickoff-xi"]').exists()).toBe(false);
  });

  it('is read-only after kickoff, pointing at Subs', async () => {
    const w = mountControls();
    await openLineup(w);
    expect(w.find('[data-testid="lineup-editor"]').exists()).toBe(false);
    const xi = w.find('[data-testid="kickoff-xi"]');
    expect(xi.text()).toContain(
      'Kick-off XI — use Subs for changes during the match'
    );
    expect(xi.find('.position-marker.clickable').exists()).toBe(false);
    expect(xi.text()).toContain('Declan M');
  });

  it('after kickoff, "Edit kickoff XI" opens the editor with Android\'s warning', async () => {
    const w = mountControls();
    await openLineup(w);
    await w.find('[data-testid="edit-kickoff-xi"]').trigger('click');
    expect(w.find('[data-testid="lineup-editor"]').exists()).toBe(true);
    expect(w.find('[data-testid="kickoff-warning"]').text()).toBe(
      'Changes here rewrite the kick-off lineup. For a sub, use Subs.'
    );
  });

  it('still lets a team with no lineup set one after kickoff', async () => {
    const w = mountControls();
    await openLineup(w);
    await w.find('[data-testid="team-2"]').trigger('click');
    expect(w.find('[data-testid="lineup-editor"]').exists()).toBe(true);
  });
});
