/**
 * Create an invite from an invite request (SB-1312).
 *
 * "Approve" on a pending request opens the Invites section with the form
 * pre-filled (email, name in the note, iPhone beta); the created invite
 * carries invite_request_id so the backend links and approves the request.
 * Approving has no other path (SB-1392); Reject emails the requester.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { ref } from 'vue';
import { mount, shallowMount, flushPromises } from '@vue/test-utils';
import AdminInvites from '@/components/admin/AdminInvites.vue';
import AdminInviteRequests from '@/components/admin/AdminInviteRequests.vue';
import AdminPanel from '@/components/AdminPanel.vue';
import { ask } from '@/composables/useMessages';
import { apiRequest } from '../helpers/api';
import { openPicker } from '../helpers/picker';
import {
  invitePrefillFromRequest,
  requesterSummary,
  linkedInviteSummary,
} from '@/utils/inviteRequests';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));

vi.mock('@/composables/useMessages', () => ({ ask: vi.fn(), tell: vi.fn() }));

const REQUEST = {
  id: 'req-1',
  email: 'pat@example.com',
  name: 'Pat Fan',
  team: 'IFA U14',
  reason: null,
  wants_ios_beta: true,
  status: 'pending',
  invitation_id: null,
  invitation: null,
  created_at: '2026-10-10T00:00:00Z',
};

const jsonResponse = (body, ok = true) =>
  Promise.resolve({ ok, json: () => Promise.resolve(body) });

let posted;
let put;
const installFetch = (requests = [REQUEST]) => {
  posted = [];
  put = [];
  global.fetch = vi.fn((url, opts = {}) => {
    if (opts.method === 'PUT') {
      put.push({ url, body: JSON.parse(opts.body) });
      return jsonResponse({ success: true });
    }
    if (opts.method === 'POST' && url.includes('/resend-email')) {
      posted.push({ url });
      return jsonResponse({ success: true });
    }
    if (opts.method === 'POST') {
      posted.push({ url, body: JSON.parse(opts.body) });
      return jsonResponse({
        id: 'inv-1',
        invite_code: 'ABCDEFGHJKLM',
        invite_type: 'club_fan',
        club_id: 10,
        expires_at: '2026-10-17T00:00:00Z',
      });
    }
    if (url.endsWith('/api/clubs'))
      return jsonResponse([{ id: 10, name: 'IFA' }]);
    if (url.includes('/api/invite-requests/stats'))
      return jsonResponse({ total: 1, pending: 1 });
    if (url.includes('/api/invite-requests')) return jsonResponse(requests);
    return jsonResponse([]);
  });
};

beforeEach(() => {
  mockAuthStore = {
    userRole: ref('admin'),
    isAdmin: ref(true),
    isClubManager: ref(false),
    getAuthHeaders: () => ({ Authorization: 'Bearer t' }),
    apiRequest,
  };
  installFetch();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('invitePrefillFromRequest', () => {
  it('puts the email, the name (as the note) and the beta opt-in in the form', () => {
    expect(invitePrefillFromRequest(REQUEST)).toEqual({
      request: { id: 'req-1', name: 'Pat Fan', email: 'pat@example.com' },
      form: {
        email: 'pat@example.com',
        note: 'Pat Fan',
        iosBeta: true,
        androidUser: false,
      },
    });
  });

  it('leaves iPhone beta off when the requester did not ask', () => {
    const prefill = invitePrefillFromRequest({
      ...REQUEST,
      wants_ios_beta: false,
    });
    expect(prefill.form.iosBeta).toBe(false);
  });

  it('suggests a team_player invite with the age group and number (SB-2001)', () => {
    const { form } = invitePrefillFromRequest({
      ...REQUEST,
      requester_role: 'player',
      age_group_id: 3,
      team_level: 'hg',
      jersey_number: 7,
    });
    expect(form).toMatchObject({
      inviteType: 'team_player',
      ageGroupId: '3',
      jerseyNumber: 7,
    });
  });

  it('suggests team_fan for one team and club_fan for a whole club', () => {
    const fan = { ...REQUEST, requester_role: 'fan' };
    expect(
      invitePrefillFromRequest({ ...fan, age_group_id: 4 }).form
    ).toMatchObject({ inviteType: 'team_fan', ageGroupId: '4' });
    const club = invitePrefillFromRequest(fan).form;
    expect(club.inviteType).toBe('club_fan');
    expect(club.ageGroupId).toBeUndefined();
    expect(club.jerseyNumber).toBeUndefined();
  });

  it('says who asked, and nothing for a request made before it was asked', () => {
    expect(
      requesterSummary({
        requester_role: 'player',
        age_group: { id: 3, name: 'U15' },
        team_level: 'hg',
        jersey_number: 0,
      })
    ).toBe('Player · U15 HG · #0');
    expect(
      requesterSummary({
        requester_role: 'fan',
        age_group: { id: 4, name: 'U16' },
        team_level: 'ad',
      })
    ).toBe('Fan · U16 AD');
    expect(requesterSummary({ requester_role: 'fan' })).toBe('Fan');
    expect(requesterSummary(REQUEST)).toBe(null);
  });

  it('summarises a linked invite', () => {
    expect(
      linkedInviteSummary({
        invite_code: 'ABCDEFGHJKLM',
        invite_type: 'club_fan',
        status: 'pending',
      })
    ).toBe('ABCDEFGHJKLM · Club Fan · pending');
  });
});

describe('AdminInvites with a request prefill', () => {
  const mountPrefilled = async () => {
    const wrapper = mount(AdminInvites, {
      props: { prefill: invitePrefillFromRequest(REQUEST) },
    });
    await flushPromises();
    return wrapper;
  };

  it('opens the form pre-filled and says which request it answers', async () => {
    const wrapper = await mountPrefilled();

    expect(
      wrapper.find('[data-testid="invite-email-input"]').element.value
    ).toBe('pat@example.com');
    expect(
      wrapper.find('[data-testid="invite-note-input"]').element.value
    ).toBe('Pat Fan');
    expect(
      wrapper.find('[data-testid="invite-ios-beta-checkbox"]').element.checked
    ).toBe(true);
    expect(
      wrapper.find('[data-testid="invite-from-request-banner"]').text()
    ).toContain('Pat Fan');
    // The admin still picks the type and club/team.
    expect(
      wrapper.find('[data-testid="invite-type-select"]').element.value
    ).toBe('');
  });

  it('sends invite_request_id with the invite, then drops the link', async () => {
    const wrapper = await mountPrefilled();
    await wrapper
      .find('[data-testid="invite-type-select"]')
      .setValue('club_fan');
    const [club] = await openPicker(wrapper, 'invite-club-select');
    await club.trigger('mousedown');
    await wrapper.find('[data-testid="create-invite-form"]').trigger('submit');
    await flushPromises();

    expect(posted).toHaveLength(1);
    expect(posted[0].url).toContain('/api/invites/admin/club-fan');
    expect(posted[0].body).toMatchObject({
      club_id: 10,
      email: 'pat@example.com',
      note: 'Pat Fan',
      ios_beta: true,
      invite_request_id: 'req-1',
    });
    expect(wrapper.emitted('prefill-done')).toHaveLength(1);
    expect(
      wrapper.find('[data-testid="invite-from-request-banner"]').exists()
    ).toBe(false);
  });

  it("Don't link keeps the fields but sends no invite_request_id", async () => {
    const wrapper = await mountPrefilled();
    await wrapper
      .find('[data-testid="invite-from-request-unlink"]')
      .trigger('click');
    await wrapper
      .find('[data-testid="invite-type-select"]')
      .setValue('club_fan');
    const [club] = await openPicker(wrapper, 'invite-club-select');
    await club.trigger('mousedown');
    await wrapper.find('[data-testid="create-invite-form"]').trigger('submit');
    await flushPromises();

    expect(posted[0].body.email).toBe('pat@example.com');
    expect(posted[0].body).not.toHaveProperty('invite_request_id');
  });

  it('without a prefill the form is empty and nothing is linked', async () => {
    const wrapper = mount(AdminInvites);
    await flushPromises();

    expect(
      wrapper.find('[data-testid="invite-from-request-banner"]').exists()
    ).toBe(false);
    expect(
      wrapper.find('[data-testid="invite-email-input"]').element.value
    ).toBe('');
  });
});

const LINKED = {
  ...REQUEST,
  status: 'approved',
  invitation_id: 'inv-1',
  invitation: {
    id: 'inv-1',
    invite_code: 'ABCDEFGHJKLM',
    invite_type: 'club_fan',
    status: 'pending',
    testflight_status: 'failed',
    testflight_error: 'HTTP 403',
  },
};

const mountRequests = async requests => {
  installFetch(requests);
  const wrapper = mount(AdminInviteRequests, {
    global: { stubs: { teleport: true } },
  });
  await flushPromises();
  return wrapper;
};

const has = (wrapper, testid) =>
  wrapper.find(`[data-testid="${testid}"]`).exists();

describe('AdminInviteRequests', () => {
  beforeEach(() => {
    ask.mockReset().mockResolvedValue(true);
  });

  it('offers only Approve and Reject on a pending request', async () => {
    const wrapper = await mountRequests([REQUEST]);

    const actions = wrapper.findAll('tbody button').map(b => b.text());
    expect(actions).toEqual(['Approve', 'Reject', 'Already a user']);
    expect(wrapper.text()).not.toContain('test approval email');
  });

  it('shows the whole reason, not a cut-off line (SB-2012)', async () => {
    const reason =
      "I heard it's great. I am happy to be a beta tester and share it with every parent on the team.";
    const wrapper = await mountRequests([{ ...REQUEST, reason }]);
    const cell = wrapper.find('[data-testid="request-reason"]');
    expect(cell.text()).toBe(reason);
    expect(cell.classes()).not.toContain('truncate');
  });

  it('Approve emits the request without changing its status', async () => {
    const wrapper = await mountRequests([REQUEST]);

    await wrapper.find('[data-testid="approve-request"]').trigger('click');
    expect(wrapper.emitted('approve')[0][0].id).toBe('req-1');
    expect(put).toHaveLength(0);
  });

  it('Reject sets the request rejected', async () => {
    const wrapper = await mountRequests([REQUEST]);

    await wrapper.find('[data-testid="reject-request"]').trigger('click');
    await flushPromises();
    expect(ask.mock.calls[0][0].message).toContain('pat@example.com');
    expect(put).toEqual([
      {
        url: 'http://localhost:8000/api/invite-requests/req-1/status',
        body: { status: 'rejected' },
      },
    ]);
  });

  it('Already a user closes the request without approving or rejecting', async () => {
    const wrapper = await mountRequests([REQUEST]);

    await wrapper
      .find('[data-testid="existing-user-request"]')
      .trigger('click');
    await flushPromises();
    expect(ask.mock.calls[0][0].message).toContain('No email');
    expect(put).toEqual([
      {
        url: 'http://localhost:8000/api/invite-requests/req-1/status',
        body: { status: 'existing_user' },
      },
    ]);
    expect(wrapper.emitted('approve')).toBeUndefined();
  });

  it('an existing-user request is labelled and can be reset', async () => {
    const wrapper = await mountRequests([
      { ...REQUEST, status: 'existing_user', reviewed_at: '2026-10-23' },
    ]);

    expect(wrapper.text()).toContain('already a user');
    expect(has(wrapper, 'reset-request')).toBe(true);
    expect(has(wrapper, 'existing-user-request')).toBe(false);
  });

  it('sends nothing when the question is answered no', async () => {
    ask.mockResolvedValue(false);
    const wrapper = await mountRequests([REQUEST]);
    await wrapper.find('[data-testid="reject-request"]').trigger('click');
    await flushPromises();
    expect(put).toHaveLength(0);
  });

  it('sends a test rejection email to the address given, touching no request', async () => {
    const wrapper = await mountRequests([REQUEST]);

    await wrapper.find('[data-testid="test-rejection-email"]').trigger('click');
    await wrapper
      .find('[data-testid="test-rejection-to"]')
      .setValue('me@example.com');
    await wrapper.find('[data-testid="test-rejection-name"]').setValue('Me');
    await wrapper.find('[data-testid="test-rejection-form"]').trigger('submit');
    await flushPromises();
    expect(posted).toEqual([
      {
        url: 'http://localhost:8000/api/invite-requests/test-rejection-email',
        body: { to_email: 'me@example.com', name: 'Me' },
      },
    ]);
    expect(put).toHaveLength(0);
    expect(has(wrapper, 'test-rejection-form')).toBe(false);
  });

  it('an approved request resends its invite, and cannot be reset', async () => {
    const wrapper = await mountRequests([LINKED]);

    expect(has(wrapper, 'reset-request')).toBe(false);
    await wrapper.find('[data-testid="resend-invite"]').trigger('click');
    await flushPromises();
    expect(posted).toEqual([
      { url: 'http://localhost:8000/api/invites/admin/inv-1/resend-email' },
    ]);
  });

  it('no resend once the invite is used', async () => {
    const wrapper = await mountRequests([
      { ...LINKED, invitation: { ...LINKED.invitation, status: 'used' } },
    ]);

    expect(has(wrapper, 'resend-invite')).toBe(false);
  });

  it('a rejected request, or one approved before invites were required, can be reset', async () => {
    for (const status of ['rejected', 'approved']) {
      const wrapper = await mountRequests([{ ...REQUEST, status }]);

      expect(has(wrapper, 'reset-request')).toBe(true);
      expect(has(wrapper, 'resend-invite')).toBe(false);
      expect(has(wrapper, 'approve-request')).toBe(false);
    }
  });

  it('shows the linked invite and its TestFlight status', async () => {
    const wrapper = await mountRequests([LINKED]);

    const linked = wrapper.find('[data-testid="linked-invite"]');
    expect(linked.text()).toContain('ABCDEFGHJKLM · Club Fan · pending');
    expect(linked.text()).toContain('TestFlight: failed');
    expect(has(wrapper, 'approve-request')).toBe(false);
  });
});

describe('AdminPanel', () => {
  it('switches to Invites with the prefill, and drops it on leaving', async () => {
    const wrapper = shallowMount(AdminPanel);
    wrapper.findComponent(AdminInviteRequests).vm.$emit('approve', REQUEST);
    await flushPromises();

    const invites = wrapper.findComponent(AdminInvites);
    expect(invites.exists()).toBe(true);
    expect(invites.props('prefill')).toEqual(invitePrefillFromRequest(REQUEST));

    await wrapper
      .find('[data-testid="admin-section-select"]')
      .setValue('invite-requests');
    await wrapper
      .find('[data-testid="admin-section-select"]')
      .setValue('invites');
    expect(wrapper.findComponent(AdminInvites).props('prefill')).toBeNull();
  });
});
