/**
 * Invitation email delivery chip (SB-1814).
 *
 * email_status comes from Resend webhooks. An invite with no tracked email
 * (the default: no address, or sent before tracking) shows no chip at all —
 * never "Not delivered".
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ref } from 'vue';
import { mount, flushPromises } from '@vue/test-utils';
import AdminInvites from '@/components/admin/AdminInvites.vue';
import { emailDelivery, inviteDeliveryHint } from '@/utils/emailDelivery';
import { ask, tell } from '@/composables/useMessages';
import { apiRequest } from '../helpers/api';

vi.mock('@/composables/useMessages', () => ({ ask: vi.fn(), tell: vi.fn() }));

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));

const invite = (overrides = {}) => ({
  id: 'inv-1',
  invite_code: 'ABCDEFGHJKLM',
  invite_type: 'club_fan',
  club_id: 10,
  clubs: { name: 'IFA' },
  email: 'pat@example.com',
  status: 'pending',
  created_at: '2026-11-27T00:00:00Z',
  email_status: null,
  email_status_at: null,
  email_status_detail: null,
  ...overrides,
});

const jsonResponse = body =>
  Promise.resolve({ ok: true, json: () => Promise.resolve(body) });

const mountWith = async invites => {
  global.fetch = vi.fn(url =>
    url.includes('/api/invites/my-invites')
      ? jsonResponse(invites)
      : jsonResponse([])
  );
  const wrapper = mount(AdminInvites);
  await flushPromises();
  return wrapper;
};

beforeEach(() => {
  mockAuthStore = {
    userRole: ref('admin'),
    isAdmin: ref(true),
    isClubManager: ref(false),
    getAuthHeaders: () => ({ Authorization: 'Bearer t' }),
    apiRequest,
  };
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('emailDelivery', () => {
  it.each([
    ['sent', 'Sending…', 'neutral'],
    ['delayed', 'Delayed', 'warning'],
    ['delivered', 'Delivered', 'success'],
    ['bounced', 'Bounced', 'danger'],
    ['failed', 'Failed', 'danger'],
    ['suppressed', 'Suppressed', 'danger'],
    ['complained', 'Spam complaint', 'danger'],
  ])('%s renders as %s', (status, label, tone) => {
    const chip = emailDelivery(invite({ email_status: status }));
    expect(chip.label).toBe(label);
    expect(chip.tone).toBe(tone);
  });

  it('renders nothing when delivery is not tracked', () => {
    expect(emailDelivery(invite())).toBeNull();
    expect(emailDelivery(invite({ email_status: undefined }))).toBeNull();
    expect(emailDelivery(invite({ email_status: 'opened' }))).toBeNull();
  });

  it('puts the bounce reason in the title', () => {
    const chip = emailDelivery(
      invite({
        email_status: 'bounced',
        email_status_detail: 'Permanent: Suppressed',
      })
    );
    expect(chip.title).toContain('Permanent: Suppressed');
  });

  it('hints only on a bounce', () => {
    expect(inviteDeliveryHint(invite({ email_status: 'bounced' }))).toBe(
      'Check the address before resending'
    );
    expect(inviteDeliveryHint(invite({ email_status: 'failed' }))).toBeNull();
    expect(inviteDeliveryHint(invite())).toBeNull();
  });
});

describe('AdminInvites delivery chip', () => {
  const row = wrapper => wrapper.find('[data-testid="invite-row-inv-1"]');

  it('shows the chip under the status', async () => {
    const wrapper = await mountWith([invite({ email_status: 'delivered' })]);
    const chip = row(wrapper).find('[data-testid="invite-delivery-chip"]');
    expect(chip.exists()).toBe(true);
    expect(chip.text()).toBe('Delivered');
    expect(
      row(wrapper).find('[data-testid="invite-delivery-hint"]').exists()
    ).toBe(false);
  });

  it('shows no chip, and no "not delivered", when status is absent', async () => {
    const wrapper = await mountWith([invite()]);
    expect(wrapper.find('[data-testid="invite-delivery-chip"]').exists()).toBe(
      false
    );
    expect(wrapper.text()).not.toMatch(/not delivered/i);
  });

  it('shows the hint on a bounced invite', async () => {
    const wrapper = await mountWith([
      invite({
        email_status: 'bounced',
        email_status_detail: 'Permanent: General',
      }),
    ]);
    const chip = row(wrapper).find('[data-testid="invite-delivery-chip"]');
    expect(chip.text()).toBe('Bounced');
    expect(chip.attributes('title')).toContain('Permanent: General');
    expect(
      row(wrapper).find('[data-testid="invite-delivery-hint"]').text()
    ).toBe('Check the address before resending');
  });
});

describe('AdminInvites: "Sending…" moves on by itself (SB-2113)', () => {
  it('fetches again until the webhook has reported, then stops', async () => {
    vi.useFakeTimers();
    try {
      const answers = [
        [invite({ email_status: 'sent' })],
        [invite({ email_status: 'delivered' })],
      ];
      let calls = 0;
      global.fetch = vi.fn(url =>
        url.includes('/api/invites/my-invites')
          ? jsonResponse(answers[Math.min(calls++, answers.length - 1)])
          : jsonResponse([])
      );
      const wrapper = mount(AdminInvites);
      await flushPromises();
      expect(wrapper.text()).toContain('Sending…');

      await vi.advanceTimersByTimeAsync(3000);
      await flushPromises();
      expect(wrapper.text()).toContain('Delivered');
      expect(wrapper.text()).not.toContain('Sending…');

      const fetched = calls;
      await vi.advanceTimersByTimeAsync(60000);
      expect(calls).toBe(fetched);
      wrapper.unmount();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe('AdminInvites: cancel and resend', () => {
  const calls = method =>
    global.fetch.mock.calls.filter(([, options]) => options?.method === method);

  it('cancels only after a yes', async () => {
    const wrapper = await mountWith([invite()]);
    ask.mockResolvedValueOnce(false);
    const cancel = wrapper.find(
      '[data-testid="invite-row-inv-1"] [data-testid="cancel-invite-button"]'
    );
    await cancel.trigger('click');
    await flushPromises();
    expect(calls('DELETE')).toHaveLength(0);

    ask.mockResolvedValueOnce(true);
    await cancel.trigger('click');
    await flushPromises();
    expect(calls('DELETE')[0][0]).toBe(
      'http://localhost:8000/api/invites/inv-1'
    );
  });

  it('says what reopening does before it emails anybody', async () => {
    const wrapper = await mountWith([invite({ status: 'expired' })]);
    ask.mockResolvedValueOnce(true);
    await wrapper.find('[data-testid="resend-invite-button"]').trigger('click');
    await flushPromises();
    expect(ask.mock.calls.at(-1)[0].message).toContain('for 30 days');
    expect(calls('POST')[0][0]).toContain('/admin/inv-1/resend-email');
    expect(tell).toHaveBeenCalledWith('Sent the invite to pat@example.com.');
  });

  it('says why the list is missing, instead of an empty one', async () => {
    global.fetch = vi.fn(url =>
      url.includes('/my-invites')
        ? Promise.resolve({
            ok: false,
            json: () => Promise.resolve({ detail: 'Try later' }),
          })
        : jsonResponse([])
    );
    const wrapper = mount(AdminInvites);
    await flushPromises();
    expect(wrapper.find('[data-testid="invites-error"]').text()).toContain(
      'Try later'
    );
    expect(wrapper.find('[data-testid="invites-empty"]').exists()).toBe(false);
  });
});
