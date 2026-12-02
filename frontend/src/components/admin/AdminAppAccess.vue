<template>
  <!--
    Admin → App access (SB-1957): signed-in users asking for the Android app
    or the iPhone beta from their profile. Approving Android turns on their
    install link; approving the iPhone beta adds their Apple Account email to
    TestFlight (its outcome shows here, with a retry).
  -->
  <div data-testid="admin-app-access">
    <div class="flex flex-wrap items-center justify-between gap-3 mb-4">
      <h2 class="text-lg font-semibold text-fg">App access requests</h2>
      <select
        v-model="statusFilter"
        class="px-3 py-2 bg-card text-fg border border-line rounded-md text-sm"
        data-testid="app-access-status-filter"
        @change="load"
      >
        <option value="pending">Pending</option>
        <option value="">All</option>
        <option value="approved">Approved</option>
        <option value="declined">Declined</option>
      </select>
    </div>

    <p v-if="loading" class="text-sm text-fg-muted">Loading…</p>
    <p
      v-else-if="error"
      class="text-sm text-red-600"
      data-testid="app-access-load-error"
    >
      {{ error }}
    </p>
    <p
      v-else-if="!requests.length"
      class="text-sm text-fg-muted"
      data-testid="app-access-empty"
    >
      No {{ statusFilter || '' }} requests.
    </p>

    <ul v-else class="divide-y divide-line border border-line rounded-lg">
      <li
        v-for="r in requests"
        :key="r.id"
        class="p-3 sm:p-4 flex flex-wrap items-start gap-3"
        data-testid="app-access-row"
        :data-platform="r.platform"
      >
        <div class="flex-1 min-w-[12rem]">
          <div class="text-sm font-semibold text-fg">
            {{ userName(r) }}
            <span
              class="ml-1 inline-block px-2 py-0.5 text-xs font-medium rounded-full"
              :class="
                r.platform === 'ios'
                  ? 'bg-blue-100 text-blue-800'
                  : 'bg-green-100 text-green-800'
              "
              >{{ PLATFORM_LABELS[r.platform] }}</span
            >
          </div>
          <div class="text-xs text-fg-muted">
            {{ r.user?.email || 'no email' }} · asked {{ when(r.created_at) }}
          </div>
          <div v-if="r.platform === 'ios'" class="text-xs text-fg-muted">
            TestFlight email: {{ r.testflight_email || '—' }}
            <span
              v-if="r.testflight_status"
              :class="
                r.testflight_status === 'added'
                  ? 'text-green-700'
                  : 'text-red-600'
              "
              data-testid="app-access-testflight"
            >
              · TestFlight {{ r.testflight_status
              }}{{ r.testflight_error ? `: ${r.testflight_error}` : '' }}
            </span>
          </div>
          <div v-if="r.note" class="text-xs text-fg mt-1">“{{ r.note }}”</div>
        </div>

        <div class="flex items-center gap-2">
          <template v-if="r.status === 'pending'">
            <button
              type="button"
              class="px-3 py-1.5 text-sm font-semibold rounded-md bg-brand-600 text-white disabled:opacity-50"
              :disabled="busy === r.id"
              data-testid="app-access-approve"
              @click="decide(r, 'approve')"
            >
              Approve
            </button>
            <button
              type="button"
              class="px-3 py-1.5 text-sm font-semibold rounded-md border border-line text-fg disabled:opacity-50"
              :disabled="busy === r.id"
              data-testid="app-access-decline"
              @click="decide(r, 'decline')"
            >
              Decline
            </button>
          </template>
          <template v-else>
            <span class="text-xs font-semibold uppercase text-fg-muted">{{
              r.status
            }}</span>
            <button
              v-if="
                r.platform === 'ios' &&
                r.status === 'approved' &&
                r.testflight_status !== 'added' &&
                r.testflight_status !== 'removed'
              "
              type="button"
              class="px-3 py-1.5 text-sm font-semibold rounded-md border border-line text-fg disabled:opacity-50"
              :disabled="busy === r.id"
              data-testid="app-access-retry"
              @click="decide(r, 'testflight/retry')"
            >
              Retry TestFlight
            </button>
          </template>
        </div>
      </li>
    </ul>

    <p
      v-if="actionError"
      class="mt-3 text-sm text-red-600"
      role="status"
      data-testid="app-access-action-error"
    >
      {{ actionError }}
    </p>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { PLATFORM_LABELS } from '@/utils/appAccess';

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

onMounted(load);
</script>
