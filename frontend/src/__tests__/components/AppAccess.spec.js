/**
 * App access (SB-1957): the profile card, the admin queue, and the row states.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    apiRequest,
    state: { profile: { email: 'pat@example.com' } },
  }),
}));

import AppAccessCard from '@/components/profiles/AppAccessCard.vue';
import AdminAppAccess from '@/components/admin/AdminAppAccess.vue';
import { appAccessRow } from '@/utils/appAccess';
import { invitePrefillFromRequest } from '@/utils/inviteRequests';

const none = { has_access: false, request: null };
const summary = (android = none, ios = none) => ({ android, ios });

describe('appAccessRow', () => {
  it('never asked is a request button, not a refusal', () => {
    expect(appAccessRow(summary(), 'android')).toMatchObject({
      state: 'none',
      canRequest: true,
      text: '',
    });
    // No summary yet (still loading or failed) reads the same.
    expect(appAccessRow(null, 'ios').state).toBe('none');
  });

  it('pending, declined, has', () => {
    const pending = {
      has_access: false,
      request: { status: 'pending', created_at: '2026-12-02T12:00:00Z' },
    };
    expect(appAccessRow(summary(pending), 'android')).toMatchObject({
      state: 'pending',
      canRequest: false,
    });
    expect(appAccessRow(summary(pending), 'android').text).toContain('Dec 2');
    const declined = { has_access: false, request: { status: 'declined' } };
    expect(appAccessRow(summary(declined), 'android')).toMatchObject({
      state: 'declined',
      canRequest: true,
    });
    expect(
      appAccessRow(summary({ has_access: true, request: null }), 'android')
        .state
    ).toBe('has');
  });

  it('an approved iPhone request TestFlight has not taken yet is not access', () => {
    const approved = {
      has_access: false,
      request: { status: 'approved', testflight_status: 'failed' },
    };
    expect(appAccessRow(summary(none, approved), 'ios')).toMatchObject({
      state: 'approving',
      canRequest: false,
    });
  });
});

describe('AppAccessCard', () => {
  beforeEach(() => apiRequest.mockReset());

  it('asks for Android in one tap and shows it pending', async () => {
    apiRequest.mockResolvedValueOnce(summary());
    const w = mount(AppAccessCard);
    await flushPromises();
    expect(
      w.find('[data-testid="app-access-android"]').attributes('data-state')
    ).toBe('none');
    apiRequest.mockResolvedValueOnce(
      summary({ has_access: false, request: { status: 'pending' } })
    );
    await w.find('[data-testid="app-access-request-android"]').trigger('click');
    await flushPromises();
    const [url, opts] = apiRequest.mock.calls[1];
    expect(url).toContain('/api/app-access/requests');
    expect(JSON.parse(opts.body)).toEqual({
      platform: 'android',
      testflight_email: null,
    });
    expect(
      w.find('[data-testid="app-access-android"]').attributes('data-state')
    ).toBe('pending');
    expect(w.find('[data-testid="app-access-message"]').text()).toContain(
      'Request sent'
    );
  });

  it('the iPhone beta asks for the Apple Account email, prefilled from the account', async () => {
    apiRequest.mockResolvedValueOnce(summary());
    const w = mount(AppAccessCard);
    await flushPromises();
    await w.find('[data-testid="app-access-request-ios"]').trigger('click');
    const input = w.find('[data-testid="app-access-ios-email"]');
    expect(input.element.value).toBe('pat@example.com');
    await input.setValue('apple@icloud.com');
    apiRequest.mockResolvedValueOnce(
      summary(none, { has_access: false, request: { status: 'pending' } })
    );
    await w.find('[data-testid="app-access-ios-form"]').trigger('submit');
    await flushPromises();
    expect(JSON.parse(apiRequest.mock.calls[1][1].body)).toEqual({
      platform: 'ios',
      testflight_email: 'apple@icloud.com',
    });
  });

  it('with Android access, the row is an install button', async () => {
    apiRequest.mockResolvedValueOnce(
      summary({ has_access: true, request: null })
    );
    const w = mount(AppAccessCard);
    await flushPromises();
    expect(w.find('[data-testid="app-access-android-install"]').exists()).toBe(
      true
    );
    expect(w.find('[data-testid="app-access-request-android"]').exists()).toBe(
      false
    );
  });

  it('a refusal shows the server reason', async () => {
    apiRequest.mockResolvedValueOnce(summary());
    const w = mount(AppAccessCard);
    await flushPromises();
    apiRequest.mockImplementationOnce(() => ({
      then: (_ok, fail) =>
        fail(
          new Error(
            'Your request for the Android app is already waiting for an admin.'
          )
        ),
    }));
    await w.find('[data-testid="app-access-request-android"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="app-access-message"]').text()).toContain(
      'already waiting'
    );
  });
});

describe('AdminAppAccess', () => {
  beforeEach(() => apiRequest.mockReset());

  const rows = [
    {
      id: 'r1',
      platform: 'android',
      status: 'pending',
      user: { display_name: 'Pat', email: 'p@x' },
      created_at: '2026-12-02',
    },
    {
      id: 'r2',
      platform: 'ios',
      status: 'approved',
      testflight_email: 'a@icloud.com',
      testflight_status: 'failed',
      testflight_error: 'HTTP 403',
      user: { username: 'sam' },
      created_at: '2026-12-01',
    },
  ];

  it('lists pending first and approves', async () => {
    apiRequest.mockResolvedValueOnce(rows);
    const w = mount(AdminAppAccess);
    await flushPromises();
    expect(apiRequest.mock.calls[0][0]).toContain(
      '/api/app-access/admin/requests?status=pending'
    );
    expect(w.findAll('[data-testid="app-access-row"]')).toHaveLength(2);
    apiRequest.mockResolvedValueOnce({}).mockResolvedValueOnce([]);
    await w.find('[data-testid="app-access-approve"]').trigger('click');
    await flushPromises();
    expect(apiRequest.mock.calls[1][0]).toContain('/requests/r1/approve');
  });

  it('a failed TestFlight add shows its error and a retry', async () => {
    apiRequest.mockResolvedValueOnce(rows);
    const w = mount(AdminAppAccess);
    await flushPromises();
    expect(w.find('[data-testid="app-access-testflight"]').text()).toContain(
      'HTTP 403'
    );
    apiRequest.mockResolvedValueOnce({}).mockResolvedValueOnce([]);
    await w.find('[data-testid="app-access-retry"]').trigger('click');
    await flushPromises();
    expect(apiRequest.mock.calls[1][0]).toContain(
      '/requests/r2/testflight/retry'
    );
  });
});

describe('invite from a request', () => {
  it('carries the Android ask into the invite form', () => {
    expect(
      invitePrefillFromRequest({ id: 'q', wants_android: true }).form
        .androidUser
    ).toBe(true);
    expect(invitePrefillFromRequest({ id: 'q' }).form.androidUser).toBe(false);
  });
});
