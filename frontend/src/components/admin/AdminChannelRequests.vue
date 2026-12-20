<template>
  <AdminPage
    title="Chat Handle Requests (old)"
    note="The old Telegram/Discord handle requests. Requests for a squad's chat channels are reviewed on the team's page, under Manage chat channels."
    testid="channel-requests"
    :loading="loading"
    loading-text="Loading requests..."
    :error="error"
    :empty="requests.length === 0"
    empty-title="No channel access requests"
    :empty-text="
      statusFilter || platformFilter
        ? 'No requests match the current filters.'
        : 'No one has requested channel access yet.'
    "
    @retry="fetchRequests"
  >
    <template #actions>
      <span v-if="stats" class="text-sm text-fg-muted">
        <span class="font-medium">{{ stats.pending_total }}</span> pending ({{
          stats.pending_telegram
        }}
        Telegram / {{ stats.pending_discord }} Discord) /
        <span class="font-medium">{{ stats.total }}</span> total
      </span>
      <AppSelect v-model="platformFilter" aria-label="Platform">
        <option value="">All Platforms</option>
        <option v-for="p in PLATFORMS" :key="p.id" :value="p.id">
          {{ p.name }}
        </option>
      </AppSelect>
      <AppSelect v-model="statusFilter" aria-label="Status">
        <option value="">All Statuses</option>
        <option value="pending">Pending</option>
        <option value="approved">Approved</option>
        <option value="denied">Denied</option>
      </AppSelect>
    </template>

    <AdminTable
      :columns="['Requester', 'Team', 'Telegram', 'Discord', 'Requested']"
    >
      <tr v-for="request in requests" :key="request.id">
        <td>
          <p class="font-medium">{{ request.user_display_name || '—' }}</p>
          <p class="text-fg-muted">{{ request.user_email || '—' }}</p>
        </td>
        <td class="text-fg-muted">{{ request.team_name || '—' }}</td>
        <td v-for="p in PLATFORMS" :key="p.id">
          <span
            v-if="request[`${p.id}_status`] === 'none'"
            class="text-xs text-fg-muted"
            >Not requested</span
          >
          <template v-else>
            <p class="mb-1">
              {{ p.prefix }}{{ request[`${p.id}_handle`] || '—' }}
            </p>
            <StatusBadge :tone="TONES[request[`${p.id}_status`]]">{{
              request[`${p.id}_status`]
            }}</StatusBadge>
            <div
              v-if="request[`${p.id}_status`] === 'pending'"
              class="-ml-2 flex"
            >
              <AppButton
                variant="quiet"
                @click="review(request, p, 'approved')"
              >
                Approve
              </AppButton>
              <AppButton variant="quiet" @click="review(request, p, 'denied')">
                Deny
              </AppButton>
            </div>
            <p
              v-else-if="request[`${p.id}_reviewed_at`]"
              class="mt-1 text-xs text-fg-muted"
            >
              {{ dayMonthYear(request[`${p.id}_reviewed_at`]) }}
            </p>
          </template>
        </td>
        <td class="whitespace-nowrap text-fg-muted">
          {{ dayMonthYear(request.created_at) }}
        </td>
      </tr>
    </AdminTable>
    <p class="mt-4 text-center text-sm text-fg-muted">
      Showing {{ requests.length }} requests
    </p>
  </AdminPage>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { ask, tell } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { dayMonthYear } from '@/utils/dates';
import AdminPage from './AdminPage.vue';
import AdminTable from './AdminTable.vue';

const PLATFORMS = [
  { id: 'telegram', name: 'Telegram', prefix: '@' },
  { id: 'discord', name: 'Discord', prefix: '' },
];
const TONES = { pending: 'warning', approved: 'success', denied: 'danger' };

const authStore = useAuthStore();
const requests = ref([]);
const stats = ref(null);
const loading = ref(true);
const error = ref('');
const statusFilter = ref('');
const platformFilter = ref('');

const api = (path, options) =>
  authStore.apiRequest(
    `${getApiBaseUrl()}/api/channel-requests${path}`,
    options
  );

const fetchRequests = async () => {
  loading.value = true;
  error.value = '';
  const params = new URLSearchParams();
  if (statusFilter.value) params.set('status', statusFilter.value);
  if (platformFilter.value) params.set('platform', platformFilter.value);
  try {
    requests.value = (await api(`?${params}`)) || [];
  } catch (err) {
    error.value = err.message || 'Failed to fetch channel requests';
  } finally {
    loading.value = false;
  }
};

const fetchStats = async () => {
  try {
    stats.value = await api('/stats');
  } catch (err) {
    console.error('Error fetching channel request stats:', err);
  }
};

const review = async (request, platform, status) => {
  const action = status === 'approved' ? 'approve' : 'deny';
  const sure = await ask({
    title: `${status === 'approved' ? 'Approve' : 'Deny'} request?`,
    message: `Are you sure you want to ${action} this ${platform.name} request?`,
    confirmText: status === 'approved' ? 'Approve' : 'Deny',
    danger: status === 'denied',
  });
  if (!sure) return;
  try {
    await api(`/${request.id}/status`, {
      method: 'PUT',
      body: JSON.stringify({ platform: platform.id, status }),
    });
    await Promise.all([fetchRequests(), fetchStats()]);
  } catch (err) {
    console.error('Error updating channel request status:', err);
    tell(`Failed to ${action} request. Please try again.`, 'danger');
  }
};

watch([statusFilter, platformFilter], fetchRequests);
onMounted(() => Promise.all([fetchRequests(), fetchStats()]));
</script>
