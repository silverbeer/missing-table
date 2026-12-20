<template>
  <AdminPage
    title="Content Reports"
    note="Live chat messages users reported. Reporting also blocked the author for the reporter."
    testid="reports"
    :loading="loading"
    loading-text="Loading reports..."
    :error="error"
    :empty="reports.length === 0"
    empty-title="No content reports"
    :empty-text="
      statusFilter
        ? 'No reports match this filter.'
        : 'Nobody has reported a chat message.'
    "
    @retry="fetchReports"
  >
    <template #actions>
      <span class="text-sm text-fg-muted" data-testid="pending-count">
        <span class="font-medium">{{ pendingCount }}</span> pending
      </span>
      <AppSelect
        v-model="statusFilter"
        aria-label="Status"
        data-testid="report-status-filter"
      >
        <option value="">All (pending first)</option>
        <option value="pending">Pending</option>
        <option value="actioned">Actioned</option>
        <option value="dismissed">Dismissed</option>
      </AppSelect>
    </template>

    <ul class="space-y-3" data-testid="reports-list">
      <li
        v-for="report in reports"
        :key="report.id"
        class="rounded-xl border border-line bg-card p-4 text-fg"
        :data-testid="`report-${report.id}`"
      >
        <div
          class="mb-2 flex flex-wrap items-center gap-2 text-sm text-fg-muted"
        >
          <StatusBadge :tone="TONES[report.status]">{{
            report.status
          }}</StatusBadge>
          <span class="font-medium text-fg">
            {{ REPORT_REASON_LABELS[report.reason] || report.reason }}
          </span>
          <span>· {{ report.reported_username || 'Deleted account' }}</span>
          <span>· match {{ report.match_id }}</span>
          <span class="ml-auto">{{ formatDate(report.created_at) }}</span>
        </div>

        <blockquote
          class="whitespace-pre-wrap wrap-break-word border-l-4 border-line pl-3"
        >
          {{ report.message_text }}
        </blockquote>
        <p v-if="report.details" class="mt-2 text-sm text-fg-muted">
          Reporter's note: {{ report.details }}
        </p>

        <div
          v-if="report.status === 'pending'"
          class="mt-3 flex flex-wrap gap-2"
        >
          <AppButton
            :disabled="acting === report.id"
            :data-testid="`dismiss-${report.id}`"
            @click="act(report, 'dismiss')"
          >
            Dismiss
          </AppButton>
          <AppButton
            :disabled="acting === report.id"
            :data-testid="`delete-message-${report.id}`"
            @click="confirmAction(report, 'delete_message')"
          >
            Delete message
          </AppButton>
          <AppButton
            v-if="report.reported_user_id"
            variant="danger"
            :disabled="acting === report.id"
            :data-testid="`ban-user-${report.id}`"
            @click="confirmAction(report, 'ban_user')"
          >
            Delete &amp; ban from chat
          </AppButton>
        </div>
        <p
          v-else-if="report.action"
          class="mt-3 text-xs text-fg-muted"
          data-testid="report-resolution"
        >
          {{ ACTION_LABELS[report.action] || report.action }}
          <template v-if="report.resolved_at">
            · {{ formatDate(report.resolved_at) }}
          </template>
        </p>
      </li>
    </ul>
  </AdminPage>

  <ConfirmModal
    :show="!!pending"
    :title="
      pending?.action === 'ban_user' ? 'Ban from chat?' : 'Delete message?'
    "
    :message="confirmMessage"
    :confirm-text="pending?.action === 'ban_user' ? 'Delete & ban' : 'Delete'"
    :loading="acting !== null"
    variant="danger"
    @confirm="runPending"
    @cancel="pending = null"
  />
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { tell } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import ConfirmModal from '@/components/ConfirmModal.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import {
  REPORT_REASON_LABELS,
  sortReportsPendingFirst,
} from '@/utils/chatSafety';
import AdminPage from './AdminPage.vue';

// Admin review queue for reported chat messages (SB-1324).
// Backend: GET / PATCH /api/admin/content-reports (backend/api/moderation.py).

const TONES = { pending: 'warning', actioned: 'danger' };
const ACTION_LABELS = {
  dismiss: 'Dismissed',
  delete_message: 'Message deleted',
  ban_user: 'Message deleted, author banned from chat',
};

const authStore = useAuthStore();

const reports = ref([]);
const loading = ref(false);
const error = ref('');
const statusFilter = ref('');
const acting = ref(null);
// { report, action } awaiting confirmation.
const pending = ref(null);

const pendingCount = computed(
  () => reports.value.filter(r => r.status === 'pending').length
);

const confirmMessage = computed(() => {
  if (!pending.value) return '';
  const who = pending.value.report.reported_username || 'this user';
  return pending.value.action === 'ban_user'
    ? `The message is deleted and ${who} can no longer post in chat. There is no unban yet.`
    : 'The message is removed from the live chat for everyone.';
});

async function fetchReports() {
  loading.value = true;
  error.value = '';
  try {
    const query = statusFilter.value ? `?status=${statusFilter.value}` : '';
    const rows = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/admin/content-reports${query}`
    );
    reports.value = sortReportsPendingFirst(Array.isArray(rows) ? rows : []);
  } catch (e) {
    error.value = e.message || 'Failed to load reports';
  } finally {
    loading.value = false;
  }
}

async function act(report, action) {
  acting.value = report.id;
  try {
    const updated = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/admin/content-reports/${report.id}`,
      { method: 'PATCH', body: JSON.stringify({ action }) }
    );
    const next = reports.value.map(r =>
      r.id === report.id ? { ...r, ...(updated || {}) } : r
    );
    reports.value = sortReportsPendingFirst(
      statusFilter.value
        ? next.filter(r => r.status === statusFilter.value)
        : next
    );
  } catch (e) {
    tell(e.message || 'Failed to update report', 'danger');
  } finally {
    acting.value = null;
  }
}

function confirmAction(report, action) {
  pending.value = { report, action };
}

async function runPending() {
  const { report, action } = pending.value;
  await act(report, action);
  pending.value = null;
}

function formatDate(value) {
  if (!value) return '';
  return new Date(value).toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

watch(statusFilter, fetchReports);
onMounted(fetchReports);
</script>
