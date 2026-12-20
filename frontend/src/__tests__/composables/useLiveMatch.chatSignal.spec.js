/**
 * useLiveMatch — chat arrives through the live_chat_signals doorbell
 * (SB-1329), not raw match_events rows, which clients can no longer read.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { flushPromises } from '@vue/test-utils';

// channel name → { table: handler }
const channels = {};

vi.mock('@/config/supabase', () => ({
  supabase: {
    channel: vi.fn(name => {
      const handlers = {};
      channels[name] = handlers;
      const ch = {
        on: vi.fn((_type, opts, handler) => {
          handlers[`${opts.table}:${opts.event}`] = handler;
          return ch;
        }),
        subscribe: vi.fn(() => ch),
      };
      return ch;
    }),
    removeChannel: vi.fn(),
  },
}));

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    isAuthenticated: { value: true },
    isAdmin: { value: false },
    isClubManager: { value: false },
    isTeamManager: { value: false },
    userTeamId: { value: null },
    apiRequest,
  }),
}));

vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

vi.mock('@/composables/useMatchLineup', () => ({
  useMatchLineup: () => ({
    homeLineup: { value: null },
    awayLineup: { value: null },
    lineupLoading: { value: false },
    fetchLineup: vi.fn(),
    fetchLineups: vi.fn(),
    saveLineup: vi.fn(),
    fetchTeamRosters: vi.fn(),
  }),
}));

import { useLiveMatch } from '@/composables/useLiveMatch';

const goal = { id: 1, event_type: 'goal' };
const chat = { id: 2, event_type: 'message', message: 'hi' };

beforeEach(() => {
  apiRequest.mockReset();
  for (const k of Object.keys(channels)) delete channels[k];
});

async function startLive() {
  apiRequest.mockResolvedValueOnce({ id: 9, recent_events: [goal] });
  const live = useLiveMatch(9);
  await flushPromises();
  return live;
}

const ring = () => channels['live_chat_signals:9']['live_chat_signals:*']();
const eventsCalls = () =>
  apiRequest.mock.calls.filter(([url]) => url.includes('/live/events'));

describe('useLiveMatch chat doorbell', () => {
  it('subscribes to the match’s chat signal', async () => {
    await startLive();
    expect(channels['live_chat_signals:9']).toBeDefined();
  });

  it('re-reads chat through the API when it rings', async () => {
    const live = await startLive();
    apiRequest.mockResolvedValueOnce([chat, goal]);

    ring();
    await flushPromises();

    expect(eventsCalls()[0][0]).toBe(
      'http://api/api/matches/9/live/events?limit=50'
    );
    expect(live.events.value.map(e => e.id)).toEqual([2, 1]);
  });

  it('coalesces rings that arrive during a fetch into one more read', async () => {
    await startLive();
    let release;
    apiRequest.mockImplementationOnce(
      () => new Promise(resolve => (release = () => resolve([goal])))
    );
    apiRequest.mockResolvedValue([chat, goal]);

    ring();
    ring();
    ring();
    release();
    await flushPromises();

    expect(eventsCalls()).toHaveLength(2);
  });

  it('a failed re-read leaves the stream as it was', async () => {
    const live = await startLive();
    apiRequest.mockRejectedValueOnce(new Error('down'));
    ring();
    await flushPromises();
    expect(live.events.value).toEqual([goal]);
  });
});

describe('reading the match again after a goal or a card (SB-2256)', () => {
  it('keeps the page up, and keeps what it had if that fails', async () => {
    const live = await startLive();
    let answer;
    apiRequest.mockReturnValueOnce(new Promise(r => (answer = r)));
    const reading = live.fetchMatchState();
    expect(live.isLoading.value).toBe(false);
    answer({ id: 9, recent_events: [] });
    await reading;
    expect(live.events.value).toEqual([]);

    vi.spyOn(console, 'error').mockImplementation(() => {});
    apiRequest.mockRejectedValueOnce(new Error('offline'));
    await live.fetchMatchState();
    expect(live.error.value).toBeNull();
    expect(live.matchState.value.id).toBe(9);
  });

  it('a first read that fails says so', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    apiRequest.mockRejectedValue(new Error('offline'));
    const live = useLiveMatch(9);
    expect(live.isLoading.value).toBe(true);
    await flushPromises();
    expect(live.error.value).toBe('offline');
  });
});
