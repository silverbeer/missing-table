<template>
  <AdminPage
    title="App access requests"
    testid="app-access"
    :loading="loading"
    :error="error"
    :empty="!requests.length"
    :empty-text="`No ${statusFilter} requests.`.replace('  ', ' ')"
    @retry="load"
  >
    <template #actions>
      <AppSelect
        v-model="statusFilter"
        aria-label="Status"
        data-testid="app-access-status-filter"
      >
        <option value="pending">Pending</option>
        <option value="">All</option>
        <option value="approved">Approved</option>
        <option value="declined">Declined</option>
      </AppSelect>
    </template>
    <template #top>
      <AppNotice
        v-if="actionError"
        class="mb-4"
        data-testid="app-access-action-error"
        >{{ actionError }}</AppNotice
      >
    </template>

    <ul
      class="divide-y divide-line rounded-xl border border-line bg-card text-fg"
    >
      <li
        v-for="r in requests"
        :key="r.id"
        class="flex flex-wrap items-start gap-3 p-3 sm:p-4"
        data-testid="app-access-row"
        :data-platform="r.platform"
      >
        <div class="min-w-48 flex-1 text-xs text-fg-muted">
          <p class="mb-1 text-sm font-semibold text-fg">
            {{ userName(r) }}
            <StatusBadge :tone="r.platform === 'ios' ? 'info' : 'success'">{{
              PLATFORM_LABELS[r.platform]
            }}</StatusBadge>
          </p>
          <p>
            {{ r.user?.email || 'no email' }} · asked {{ when(r.created_at) }}
          </p>
          <p v-if="r.platform === 'ios'">
            TestFlight email: {{ r.testflight_email || '—' }}
            <span
              v-if="r.testflight_status"
              :class="
                r.testflight_status === 'added' ? 'text-success' : 'text-danger'
              "
              data-testid="app-access-testflight"
            >
              · TestFlight {{ r.testflight_status
              }}{{ r.testflight_error ? `: ${r.testflight_error}` : '' }}
            </span>
          </p>
          <p v-if="r.note" class="mt-1 text-fg">“{{ r.note }}”</p>
        </div>

        <div class="flex items-center gap-2">
          <template v-if="r.status === 'pending'">
            <AppButton
              variant="primary"
              :disabled="busy === r.id"
              data-testid="app-access-approve"
              @click="decide(r, 'approve')"
            >
              Approve
            </AppButton>
            <AppButton
              :disabled="busy === r.id"
              data-testid="app-access-decline"
              @click="decide(r, 'decline')"
            >
              Decline
            </AppButton>
          </template>
          <template v-else>
            <StatusBadge>{{ r.status }}</StatusBadge>
            <AppButton
              v-if="
                r.platform === 'ios' &&
                r.status === 'approved' &&
                (!r.testflight_status || canRetryTestflight(r))
              "
              :disabled="busy === r.id"
              data-testid="app-access-retry"
              @click="decide(r, 'testflight/retry')"
            >
              Retry TestFlight
            </AppButton>
          </template>
        </div>
      </li>
    </ul>
  </AdminPage>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { PLATFORM_LABELS } from '@/utils/appAccess';
import { canRetryTestflight } from '@/utils/invites';
import AdminPage from './AdminPage.vue';

/**
 * Signed-in users asking for the Android app or the iPhone beta from their
 * profile (SB-1957). Approving Android turns on their install link; approving
 * the iPhone beta adds their Apple Account email to TestFlight, whose outcome
 * shows here, with a retry.
 */

const authStore = useAuthStore();
const requests = ref([]);
const statusFilter = ref('pending');
const loading = ref(false);
const error = ref('');
const busy = ref(null);
const actionError = ref('');

const base = () => `${getApiBaseUrl()}/api/app-access/admin/requests`;

async function load() {
  loading.value = true;
  error.value = '';
  try {
    const q = statusFilter.value ? `?status=${statusFilter.value}` : '';
    requests.value = (await authStore.apiRequest(`${base()}${q}`)) || [];
  } catch {
    error.value = "Couldn't load app access requests.";
  } finally {
    loading.value = false;
  }
}

async function decide(r, action) {
  busy.value = r.id;
  actionError.value = '';
  try {
    await authStore.apiRequest(`${base()}/${r.id}/${action}`, {
      method: 'POST',
      body: JSON.stringify({}),
    });
    await load();
  } catch (e) {
    actionError.value = e?.message || "Couldn't update the request.";
  } finally {
    busy.value = null;
  }
}

const userName = r =>
  r.user?.display_name || r.user?.username || 'Deleted user';
const when = iso => {
  const d = new Date(iso || '');
  return Number.isNaN(d.getTime())
    ? '—'
    : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
};

watch(statusFilter, load);
onMounted(load);
</script>
