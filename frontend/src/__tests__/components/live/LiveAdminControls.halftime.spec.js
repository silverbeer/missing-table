/**
 * LiveAdminControls — half-time countdown + backdated 2nd-half start (SB-1353).
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount } from '@vue/test-utils';
import LiveAdminControls from '@/components/live/LiveAdminControls.vue';

vi.mock('@/composables/useMessages', () => ({ ask: vi.fn(), tell: vi.fn() }));
import { ask } from '@/composables/useMessages';
import { mountControls } from './controls';

const HT = '2026-10-19T15:00:00.000Z';
const at = (min, sec = 0) => Date.parse(HT) + (min * 60 + sec) * 1000;

const mountAt = (minutes, seconds = 0, halftimeStart = HT) => {
  vi.setSystemTime(at(minutes, seconds));
  return mount(LiveAdminControls, {
    props: {
      matchState: {
        home_team_id: 1,
        away_team_id: 2,
        home_team_name: 'Home FC',
        away_team_name: 'Away FC',
        half_duration: 45,
        halftime_start: halftimeStart,
      },
      matchPeriod: 'Halftime',
    },
  });
};

const countdown = w => w.find('[data-testid="halftime-countdown"]');
const startBtn = w => w.find('[data-testid="start-second-half"]');

describe('LiveAdminControls half-time countdown (SB-1353)', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('shows time left in the break and ticks every second', async () => {
    const w = mountAt(2, 18);
    expect(countdown(w).text()).toBe('Half time · 7:42 left');
    expect(countdown(w).classes()).not.toContain('text-danger');

    await vi.advanceTimersByTimeAsync(1000);
    expect(countdown(w).text()).toBe('Half time · 7:41 left');
  });

  it('turns red once the break is overdue', () => {
    const w = mountAt(12, 15);
    expect(countdown(w).text()).toBe('2nd half overdue · +2:15');
    expect(countdown(w).classes()).toContain('text-danger');
    expect(startBtn(w).classes()).toContain('bg-danger-solid');
  });

  it('shows no countdown without a halftime_start', () => {
    const w = mountAt(3, 0, null);
    expect(countdown(w).exists()).toBe(false);
  });

  it('starts the 2nd half immediately when not overdue', async () => {
    const w = mountAt(5);
    await startBtn(w).trigger('click');
    expect(w.find('[data-testid="second-half-modal"]').exists()).toBe(false);
    expect(w.emitted('update-clock')[0]).toEqual(['start_second_half']);
  });

  it('starts immediately when overdue by under a minute', async () => {
    const w = mountAt(10, 30);
    await startBtn(w).trigger('click');
    expect(w.find('[data-testid="second-half-modal"]').exists()).toBe(false);
    expect(w.emitted('update-clock')[0]).toEqual(['start_second_half']);
  });

  it('offers a backdated start when overdue', async () => {
    const w = mountAt(14);
    await startBtn(w).trigger('click');
    const modal = w.find('[data-testid="second-half-modal"]');
    expect(modal.exists()).toBe(true);
    expect(modal.text()).toContain('Start the 2nd half');
    expect(modal.text()).toContain('The 10-minute break ended at');
    expect(w.emitted('update-clock')).toBeUndefined();

    await w.find('[data-testid="second-half-at-break-end"]').trigger('click');
    expect(w.emitted('update-clock')[0]).toEqual([
      { action: 'start_second_half', occurred_at: '2026-10-19T15:10:00.000Z' },
    ]);
    expect(w.find('[data-testid="second-half-modal"]').exists()).toBe(false);
  });

  it('"Just now" sends a plain start', async () => {
    const w = mountAt(14);
    await startBtn(w).trigger('click');
    await w.find('[data-testid="second-half-now"]').trigger('click');
    expect(w.emitted('update-clock')[0]).toEqual(['start_second_half']);
  });

  it('Cancel closes the modal without emitting', async () => {
    const w = mountAt(14);
    await startBtn(w).trigger('click');
    await w.find('[data-testid="second-half-cancel"]').trigger('click');
    expect(w.find('[data-testid="second-half-modal"]').exists()).toBe(false);
    expect(w.emitted('update-clock')).toBeUndefined();
  });
});

describe('buttons that ask first', () => {
  const minutesIn = m => new Date(Date.now() - m * 60000).toISOString();
  beforeEach(() => ask.mockReset());

  it('half-time near the end of the half just happens', async () => {
    const c = mountControls({ match: { kickoff_time: minutesIn(44) } });
    await c.tap('half-time');
    expect(ask).not.toHaveBeenCalled();
    expect(c.sent('update-clock')).toEqual(['start_halftime']);
  });

  it('half-time long before it asks, and Cancel plays on', async () => {
    const c = mountControls({ match: { kickoff_time: minutesIn(12) } });
    ask.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
    await c.tap('half-time');
    expect(ask.mock.calls[0][0].message).toContain('Only 12:0');
    expect(c.sent('update-clock')).toBeUndefined();
    await c.tap('half-time');
    expect(c.sent('update-clock')).toEqual(['start_halftime']);
  });

  it('back to the first half says where the clock resumes', async () => {
    const c = mountControls({
      matchPeriod: 'Halftime',
      match: { kickoff_time: minutesIn(47) },
    });
    ask.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
    await c.tap('back-to-first-half');
    expect(ask.mock.calls[0][0].message).toContain('resume at 47:0');
    expect(c.sent('update-clock')).toBeUndefined();
    await c.tap('back-to-first-half');
    expect(c.sent('update-clock')).toEqual(['cancel_halftime']);
  });

  it('reopening a finished match', async () => {
    const c = mountControls({ matchPeriod: 'Full Time' });
    ask.mockResolvedValueOnce(false).mockResolvedValueOnce(true);
    await c.tap('reopen-match');
    expect(c.w.emitted('reopen-match')).toBeUndefined();
    await c.tap('reopen-match');
    expect(c.w.emitted('reopen-match')).toHaveLength(1);
  });
});
