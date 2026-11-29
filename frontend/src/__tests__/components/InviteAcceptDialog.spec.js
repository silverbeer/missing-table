/**
 * InviteAcceptDialog — a signed-in user opens an invite link (SB-1864).
 *
 * Signup never touches an existing account, so App.vue hands ?code= to this
 * dialog when someone is already signed in: validate, ask "Join X as Y?",
 * then POST /api/invites/accept through the auth store. Errors are generic.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import InviteAcceptDialog from '@/components/InviteAcceptDialog.vue';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://api' }));

const MANAGER_INVITE = {
  valid: true,
  invite_type: 'team_manager',
  team_name: 'IFA U15',
  club_name: null,
};

const validateReturns = (body, ok = true) => {
  global.fetch = vi.fn(() =>
    Promise.resolve({ ok, json: () => Promise.resolve(body) })
  );
};

const mountDialog = async (code = 'ABCDEFGHJKLM') => {
  const wrapper = mount(InviteAcceptDialog, { props: { code } });
  await flushPromises();
  return wrapper;
};

const button = (wrapper, label) =>
  wrapper.findAll('button').find(b => b.text() === label);

describe('InviteAcceptDialog', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    mockAuthStore = {
      acceptInvite: vi.fn(() =>
        Promise.resolve({ success: true, data: { role_changed: true } })
      ),
    };
  });

  afterEach(() => {
    global.fetch = originalFetch;
  });

  it('validates the code and asks to join the team in the invite role', async () => {
    validateReturns(MANAGER_INVITE);
    const wrapper = await mountDialog();

    expect(global.fetch).toHaveBeenCalledWith(
      'http://api/api/invites/validate/ABCDEFGHJKLM'
    );
    expect(wrapper.text()).toContain('Join IFA U15 as a manager?');
    expect(mockAuthStore.acceptInvite).not.toHaveBeenCalled();
  });

  it('names the club for a club invite', async () => {
    validateReturns({
      valid: true,
      invite_type: 'club_fan',
      team_name: null,
      club_name: 'IFA',
    });
    const wrapper = await mountDialog();

    expect(wrapper.text()).toContain('Join IFA as a fan?');
  });

  it('accepts on confirm and reports done', async () => {
    validateReturns(MANAGER_INVITE);
    const wrapper = await mountDialog();

    await button(wrapper, 'Join').trigger('click');
    await flushPromises();

    expect(mockAuthStore.acceptInvite).toHaveBeenCalledWith('ABCDEFGHJKLM');
    expect(wrapper.emitted('done')).toEqual([[{ role_changed: true }]]);
  });

  it('declining accepts nothing', async () => {
    validateReturns(MANAGER_INVITE);
    const wrapper = await mountDialog();

    await button(wrapper, 'Not now').trigger('click');

    expect(mockAuthStore.acceptInvite).not.toHaveBeenCalled();
    expect(wrapper.emitted('done')).toHaveLength(1);
  });

  it('shows a generic error, not the server reason, when accepting fails', async () => {
    validateReturns(MANAGER_INVITE);
    mockAuthStore.acceptInvite = vi.fn(() =>
      Promise.resolve({
        success: false,
        error: 'This invite was sent to a different account',
      })
    );
    const wrapper = await mountDialog();

    await button(wrapper, 'Join').trigger('click');
    await flushPromises();

    const error = wrapper.find('[data-testid="invite-accept-error"]');
    expect(error.exists()).toBe(true);
    expect(error.text()).not.toContain('different account');
    expect(wrapper.emitted('done')).toBeUndefined();
  });

  it('an invalid or used invite says so generically and offers nothing to accept', async () => {
    validateReturns({ detail: 'Invalid or expired invite code' }, false);
    const wrapper = await mountDialog();

    expect(wrapper.text()).toContain("This invite can't be used");
    expect(button(wrapper, 'Join')).toBeUndefined();
    await button(wrapper, 'OK').trigger('click');
    expect(wrapper.emitted('done')).toHaveLength(1);
    expect(mockAuthStore.acceptInvite).not.toHaveBeenCalled();
  });

  it('an unclaimable roster invite is treated as invalid', async () => {
    validateReturns({
      ...MANAGER_INVITE,
      invite_type: 'team_player',
      claimable: false,
    });
    const wrapper = await mountDialog();

    expect(wrapper.text()).toContain("This invite can't be used");
  });
});
