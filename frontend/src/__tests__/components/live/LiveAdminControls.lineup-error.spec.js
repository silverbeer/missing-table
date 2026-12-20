/** A lineup section that cannot be read, or not saved, says so (SB-118). */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises } from '@vue/test-utils';

vi.mock('@/composables/useMessages', () => ({ ask: vi.fn(), tell: vi.fn() }));
import { tell } from '@/composables/useMessages';
import { mountControls } from './controls';

beforeEach(() => {
  tell.mockReset();
  vi.spyOn(console, 'error').mockImplementation(() => {});
});

describe('reading the lineups', () => {
  it('a failure shows no editor, and Retry reads them again', async () => {
    const fetchRosters = vi
      .fn()
      .mockRejectedValueOnce(new Error('blip'))
      .mockResolvedValue({ home: [], away: [] });
    const c = mountControls({ matchPeriod: 'Not Started', fetchRosters });
    await c.tap('lineup-toggle');
    expect(c.get('lineup-error').text()).toContain('Could not load lineups');
    expect(c.has('lineup-editor')).toBe(false);

    await c.tap('lineup-retry');
    expect(fetchRosters).toHaveBeenCalledTimes(2);
    expect(c.has('lineup-error')).toBe(false);
    expect(c.has('lineup-editor')).toBe(true);
  });

  it('reads them once, however often the section is opened', async () => {
    const lineup = { formation_name: '4-3-3', positions: [] };
    const c = mountControls({
      matchPeriod: 'Not Started',
      homeLineup: lineup,
      awayLineup: lineup,
    });
    for (let i = 0; i < 3; i++) await c.tap('lineup-toggle');
    expect(c.w.props('fetchRosters')).toHaveBeenCalledTimes(1);
    expect(c.w.props('fetchLineups')).toHaveBeenCalledTimes(1);
  });
});

it('looks again for a lineup a team did not have', async () => {
  const c = mountControls();
  await c.tap('open-subs');
  await c.tap('modal-close');
  await c.tap('open-subs');
  expect(c.w.props('fetchLineups')).toHaveBeenCalledTimes(2);
  expect(c.w.props('fetchRosters')).toHaveBeenCalledTimes(1);
});

describe('saving a lineup', () => {
  it.each([
    ['refused', () => Promise.resolve({ success: false, error: 'boom' })],
    ['lost', () => Promise.reject(new Error('boom'))],
  ])(
    'says why when it is %s, and can be tried again',
    async (_, saveLineup) => {
      const c = mountControls({ matchPeriod: 'Not Started', saveLineup });
      await c.tap('lineup-toggle');
      const editor = () => c.w.findComponent({ name: 'LineupManager' });
      editor().vm.$emit('save', { formation_name: '4-3-3', positions: [] });
      await flushPromises();
      expect(tell).toHaveBeenCalledWith('boom', 'danger');
      expect(editor().props('saving')).toBe(false);
    }
  );
});
