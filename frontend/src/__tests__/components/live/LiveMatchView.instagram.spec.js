/**
 * SB-2038: ending the match opens the Instagram preview; nothing posts itself.
 */
import { describe, it, expect, vi } from 'vitest';
import { ref, computed } from 'vue';
import { config, flushPromises, mount } from '@vue/test-utils';

const matchState = ref({
  home_team_id: 1,
  away_team_id: 2,
  match_status: 'live',
});
const instagramFinal = ref({ available: true, posted: false });
const updateClock = vi.fn(async () => ({ success: true }));

vi.mock('@/composables/useLiveMatch', () => ({
  useLiveMatch: () => ({
    matchState,
    events: ref([]),
    isLoading: ref(false),
    error: ref(null),
    isConnected: ref(true),
    clockDisplayFormatted: computed(() => '90:00'),
    isInStoppage: computed(() => false),
    matchPeriod: computed(() => '2nd Half'),
    canManage: computed(() => true),
    instagramStories: ref({ available: false, enabled: false }),
    instagramFinal,
    setInstagramStories: vi.fn(),
    updateClock,
    reopenMatch: vi.fn(),
    postGoal: vi.fn(),
    postCard: vi.fn(),
    postMessage: vi.fn(),
    deleteEvent: vi.fn(),
    loadMoreEvents: vi.fn(),
    fetchMatchState: vi.fn(),
    fetchTeamRosters: vi.fn(),
    homeLineup: ref(null),
    awayLineup: ref(null),
    fetchLineups: vi.fn(),
    saveLineup: vi.fn(),
  }),
}));
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ state: { user: { id: 'me' } }, apiRequest: vi.fn() }),
}));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

import LiveMatchView from '@/components/live/LiveMatchView.vue';

config.global.stubs = { teleport: true };

const mountView = () =>
  mount(LiveMatchView, {
    props: { matchId: 7 },
    global: {
      stubs: {
        teleport: true,
        LiveScoreboard: true,
        InstagramFinalSheet: {
          props: ['open', 'matchId'],
          template: '<div data-testid="sheet" :data-open="String(open)" />',
        },
      },
    },
  });

describe('LiveMatchView Instagram final post', () => {
  it('ending the match opens the preview sheet', async () => {
    const w = mountView();
    expect(w.find('[data-testid="sheet"]').attributes('data-open')).toBe(
      'false'
    );
    await w
      .findComponent({ name: 'LiveAdminControls' })
      .vm.$emit('update-clock', 'end_match');
    await flushPromises();
    expect(updateClock).toHaveBeenCalledWith('end_match');
    expect(w.find('[data-testid="sheet"]').attributes('data-open')).toBe(
      'true'
    );
  });

  it('a finished, unposted match offers the preview again', async () => {
    matchState.value = { ...matchState.value, match_status: 'completed' };
    const w = mountView();
    await w.find('[data-testid="ig-final-open"] button').trigger('click');
    expect(w.find('[data-testid="sheet"]').attributes('data-open')).toBe(
      'true'
    );
  });

  it('once posted, no button', async () => {
    instagramFinal.value = { available: true, posted: true };
    const w = mountView();
    expect(w.find('[data-testid="ig-final-open"]').exists()).toBe(false);
  });
});
