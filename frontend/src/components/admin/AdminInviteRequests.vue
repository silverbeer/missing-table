<template>
  <AdminPage
    title="Invite Requests"
    testid="invite-requests"
    :loading="loading"
    loading-text="Loading requests..."
    :error="error"
    :empty="requests.length === 0"
    empty-title="No invite requests"
    :empty-text="emptyText"
    @retry="fetchRequests"
  >
    <template #actions>
      <span v-if="stats" class="text-sm text-fg-muted">
        <span class="font-medium">{{ stats.pending }}</span> pending /
        <span class="font-medium">{{ stats.total }}</span> total
      </span>
      <AppCheck v-model="iosBetaOnly" data-testid="ios-beta-filter">
        iPhone beta only
      </AppCheck>
      <AppCheck v-model="androidOnly" data-testid="android-filter">
        Android only
      </AppCheck>
      <AppSelect v-model="statusFilter" aria-label="Status">
        <option value="">All Requests</option>
        <option value="pending">Pending</option>
        <option value="approved">Approved</option>
        <option value="rejected">Rejected</option>
        <option value="existing_user">Already a user</option>
      </AppSelect>
      <AppButton data-testid="test-rejection-email" @click="testing = true">
        Send test rejection email
      </AppButton>
    </template>

    <AdminTable
      :columns="['Requester', 'Team', 'Reason', 'Status', 'Date', 'Actions']"
    >
      <tr v-for="request in requests" :key="request.id">
        <td>
          <p class="font-medium">{{ request.name }}</p>
          <p class="text-fg-muted">{{ request.email }}</p>
          <p class="mt-1 flex gap-1">
            <StatusBadge
              v-if="request.wants_ios_beta"
              tone="info"
              data-testid="ios-beta-badge"
              >iPhone beta</StatusBadge
            >
            <StatusBadge
              v-if="request.wants_android"
              tone="success"
              data-testid="android-badge"
              >Android</StatusBadge
            >
          </p>
        </td>
        <td class="text-fg-muted">
          {{ request.team || '—' }}
          <!-- Who asked (SB-2001); absent on older requests. -->
          <p
            v-if="requesterSummary(request)"
            class="mt-0.5 text-xs text-fg"
            data-testid="requester-summary"
          >
            {{ requesterSummary(request) }}
          </p>
        </td>
        <!-- The whole reason, wrapped: cut off, nobody could read it
             (SB-2012). -->
        <td
          class="min-w-[16rem] max-w-md whitespace-pre-line wrap-break-word"
          data-testid="request-reason"
        >
          {{ request.reason || '—' }}
        </td>
        <td>
          <StatusBadge :tone="STATUSES[request.status]?.tone">{{
            STATUSES[request.status]?.label || request.status
          }}</StatusBadge>
          <div
            v-if="request.invitation"
            class="mt-1 text-xs text-fg-muted"
            data-testid="linked-invite"
          >
            <p class="font-mono">
              {{ linkedInviteSummary(request.invitation) }}
            </p>
            <InviteTestflight :invite="request.invitation" class="mt-1" />
          </div>
        </td>
        <td class="whitespace-nowrap text-fg-muted">
          {{ dayMonthYear(request.created_at) }}
        </td>
        <td>
          <div
            v-if="request.status === 'pending'"
            class="-my-3 -ml-2 flex flex-wrap"
          >
            <AppButton
              v-if="!request.invitation_id"
              variant="quiet"
              data-testid="approve-request"
              @click="emit('approve', request)"
            >
              Approve
            </AppButton>
            <AppButton
              variant="quiet"
              data-testid="reject-request"
              @click="reject(request)"
            >
              Reject
            </AppButton>
            <AppButton
              variant="quiet"
              class="whitespace-nowrap"
              data-testid="existing-user-request"
              @click="markExistingUser(request)"
            >
              Already a user
            </AppButton>
          </div>
          <template v-else>
            <p v-if="request.reviewed_at" class="text-xs text-fg-muted">
              {{ dayMonthYear(request.reviewed_at) }}
            </p>
            <AppButton
              v-if="canResendInvite(inviteOf(request))"
              variant="quiet"
              class="-ml-2 whitespace-nowrap"
              data-testid="resend-invite"
              :disabled="resending.has(request.id)"
              @click="resend(request)"
            >
              {{ resending.has(request.id) ? 'Sending…' : resendText(request) }}
            </AppButton>
            <!-- A linked request's invitation exists; it can't be undone here. -->
            <AppButton
              v-if="!request.invitation_id"
              variant="quiet"
              class="-ml-2"
              data-testid="reset-request"
              @click="reset(request)"
            >
              Reset
            </AppButton>
          </template>
        </td>
      </tr>
    </AdminTable>
    <p class="mt-4 text-center text-sm text-fg-muted">
      Showing {{ requests.length }} requests
    </p>
  </AdminPage>

  <TestRejectionDialog v-if="testing" @close="testing = false" />
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { ask, tell } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { dayMonthYear } from '@/utils/dates';
import { linkedInviteSummary, requesterSummary } from '@/utils/inviteRequests';
import {
  canResendInvite,
  resendConfirmText,
  resendLabel,
} from '@/utils/inviteResend';
import AdminPage from './AdminPage.vue';
import AdminTable from './AdminTable.vue';
import InviteTestflight from './invites/InviteTestflight.vue';
import TestRejectionDialog from './invites/TestRejectionDialog.vue';

// "Approve" hands the request to AdminPanel, which opens the invite form
// pre-filled from it (SB-1312). Sending that invite is what approves the
// request (SB-1392) - there is no approval without an invitation.
const emit = defineEmits(['approve']);

const STATUSES = {
  pending: { tone: 'warning' },
  approved: { tone: 'success' },
  rejected: { tone: 'danger' },
  existing_user: { tone: 'info', label: 'already a user' },
};

const authStore = useAuthStore();
const requests = ref([]);
const stats = ref(null);
const loading = ref(true);
const error = ref('');
const statusFilter = ref('');
const iosBetaOnly = ref(false);
const androidOnly = ref(false);
const resending = reactive(new Set());
const testing = ref(false);

const request = (path, options) =>
  authStore.apiRequest(`${getApiBaseUrl()}/api${path}`, options);

const emptyText = computed(() => {
  const filters = [
    statusFilter.value,
    iosBetaOnly.value && 'iPhone beta',
    androidOnly.value && 'Android',
  ].filter(Boolean);
  return filters.length
    ? `No ${filters.join(' ')} requests found.`
    : 'No one has requested an invite yet.';
});

const fetchRequests = async () => {
  loading.value = true;
  error.value = '';
  const params = new URLSearchParams();
  if (statusFilter.value) params.set('status', statusFilter.value);
  if (iosBetaOnly.value) params.set('ios_beta', 'true');
  if (androidOnly.value) params.set('android', 'true');
  try {
    requests.value = (await request(`/invite-requests?${params}`)) || [];
  } catch (err) {
    error.value = err.message || 'Failed to fetch invite requests';
  } finally {
    loading.value = false;
  }
};

const fetchStats = async () => {
  try {
    stats.value = await request('/invite-requests/stats');
  } catch (err) {
    console.error('Error fetching stats:', err);
  }
};

const refresh = () => Promise.all([fetchRequests(), fetchStats()]);

const setStatus = async (id, status, failure) => {
  try {
    await request(`/invite-requests/${id}/status`, {
      method: 'PUT',
      body: JSON.stringify({ status }),
    });
    await refresh();
  } catch (err) {
    console.error(`${failure}:`, err);
    tell(`${failure}. Please try again.`, 'danger');
  }
};

// The backend emails the requester (SB-1392).
const reject = async ({ id, email }) => {
  const sure = await ask({
    title: 'Reject request?',
    message: `Reject this request? ${email} will be emailed.`,
    confirmText: 'Reject',
    danger: true,
  });
  if (sure) await setStatus(id, 'rejected', 'Failed to reject request');
};

// Somebody who already has an account (SB-1408): no email, no invite. Reject
// would tell them they weren't approved.
const markExistingUser = async ({ id, email }) => {
  const sure = await ask({
    title: 'Already a user?',
    message: `Close this request? ${email} already has an account. No email is sent.`,
    confirmText: 'Close request',
  });
  if (sure) await setStatus(id, 'existing_user', 'Failed to close request');
};

// A decided request can be approved or rejected again.
const reset = async ({ id }) => {
  const sure = await ask({
    title: 'Reset request?',
    message: 'Reset this request to pending? Clears the review.',
    confirmText: 'Reset',
  });
  if (sure) await setStatus(id, 'pending', 'Failed to reset request');
};

// The linked invitation, addressed to the requester (SB-1962).
const inviteOf = ({ invitation, email }) =>
  invitation ? { ...invitation, email } : null;
const resendText = item =>
  item.invitation.status === 'pending'
    ? 'Resend invite'
    : resendLabel(item.invitation);

const resend = async item => {
  const sure = await ask({
    title: `${resendText(item)}?`,
    message: resendConfirmText(inviteOf(item)),
    confirmText: resendText(item),
  });
  if (!sure) return;
  resending.add(item.id);
  try {
    await request(`/invites/admin/${item.invitation.id}/resend-email`, {
      method: 'POST',
    });
    tell(`Resent the invite email to ${item.email}.`);
  } catch (err) {
    tell(`Failed to resend: ${err.message}`, 'danger');
  } finally {
    resending.delete(item.id);
  }
};

watch([statusFilter, iosBetaOnly, androidOnly], fetchRequests);
onMounted(refresh);
</script>
