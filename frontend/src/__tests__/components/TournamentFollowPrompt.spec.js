/**
 * TournamentFollowPrompt (SB-1921): the Fest page asks parents to follow
 * their team — that team's Follow button when one is shown, otherwise a
 * dismissible nudge for viewers who follow nobody yet.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

const isAuthenticatedRef = { value: true };
const apiRequestMock = vi.fn();

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    isAuthenticated: isAuthenticatedRef,
    apiRequest: apiRequestMock,
  }),
}));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://test' }));

import TournamentFollowPrompt from '@/components/TournamentFollowPrompt.vue';
import { _resetTeamFollowsForTest } from '@/composables/useTeamFollows';
import { OPEN_NOTIFICATION_SETTINGS } from '@/utils/notificationSettings';

const mountPrompt = async (props = {}, follows = []) => {
  apiRequestMock.mockResolvedValue({ follows });
  const w = mount(TournamentFollowPrompt, {
    props: { tournamentId: 9, ...props },
  });
  await flushPromises();
  return w;
};
const prompt = w => w.find('[data-testid="tournament-follow-prompt"]');

beforeEach(() => {
  apiRequestMock.mockReset();
  isAuthenticatedRef.value = true;
  _resetTeamFollowsForTest();
  localStorage.clear();
});
afterEach(() => localStorage.clear());

describe('TournamentFollowPrompt', () => {
  it('a selected team: that squad, with its Follow button', async () => {
    const w = await mountPrompt({
      team: { team_id: 29, name: 'New England Revolution' },
      ageGroupId: 3,
      ageName: 'U15',
    });
    expect(prompt(w).attributes('data-mode')).toBe('team');
    expect(w.find('[data-testid="follow-prompt-title"]').text()).toBe(
      'Follow New England Revolution · U15'
    );
    expect(w.find('[data-testid="follow-button"]').exists()).toBe(true);
  });

  it('no team and no follows: the nudge', async () => {
    const w = await mountPrompt();
    expect(prompt(w).attributes('data-mode')).toBe('nudge');
    expect(w.text()).toContain('Search for your team, then tap Follow.');
    expect(w.find('[data-testid="follow-button"]').exists()).toBe(false);
  });

  it('no team but already following someone: nothing', async () => {
    const w = await mountPrompt({}, [{ team_id: 5, age_group_id: null }]);
    expect(prompt(w).exists()).toBe(false);
  });

  it('a dismissed nudge stays dismissed for that tournament', async () => {
    const w = await mountPrompt();
    await w.find('[data-testid="follow-prompt-dismiss"]').trigger('click');
    expect(prompt(w).exists()).toBe(false);
    const again = await mountPrompt();
    expect(prompt(again).exists()).toBe(false);
    const other = await mountPrompt({ tournamentId: 4 });
    expect(prompt(other).exists()).toBe(true);
  });

  it('a selected team shows even after the nudge was dismissed', async () => {
    localStorage.setItem('mt.followPrompt.dismissed.9', '1');
    const w = await mountPrompt({ team: { team_id: 29, name: 'Revs' } });
    expect(prompt(w).attributes('data-mode')).toBe('team');
  });

  it('signed out: nothing', async () => {
    isAuthenticatedRef.value = false;
    const w = await mountPrompt({ team: { team_id: 29, name: 'Revs' } });
    expect(prompt(w).exists()).toBe(false);
  });

  it('Notification settings asks the app to open them', async () => {
    const heard = vi.fn();
    window.addEventListener(OPEN_NOTIFICATION_SETTINGS, heard);
    const w = await mountPrompt();
    await w.find('[data-testid="follow-prompt-settings"]').trigger('click');
    expect(heard).toHaveBeenCalledTimes(1);
    window.removeEventListener(OPEN_NOTIFICATION_SETTINGS, heard);
  });
});
