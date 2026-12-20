<template>
  <AdminPage
    testid="login-history"
    :loading="loading"
    loading-text="Loading events..."
    :error="error"
    :empty="events.length === 0"
    empty-text="No login events found."
    @retry="load"
  >
    <template #actions>
      <div class="w-48">
        <AppInput
          v-model="username"
          placeholder="Filter by username..."
          aria-label="Filter by username"
          data-testid="login-username"
        />
      </div>
      <AppSelect v-model="success" aria-label="Result">
        <option value="">All results</option>
        <option value="true">Success only</option>
        <option value="false">Failures only</option>
      </AppSelect>
    </template>

    <AdminTable :columns="['Time', 'Username', 'Result', 'IP Address', 'Role']">
      <tr v-for="event in events" :key="event.id">
        <td class="whitespace-nowrap text-fg-muted">
          {{ dateTime(event.created_at) }}
        </td>
        <td class="font-mono">{{ event.username }}</td>
        <td>
          <StatusBadge v-if="event.success" tone="success">Success</StatusBadge>
          <StatusBadge v-else tone="danger"
            >Failed{{
              event.failure_reason ? ` (${event.failure_reason})` : ''
            }}</StatusBadge
          >
        </td>
        <td class="font-mono text-xs text-fg-muted">
          {{ event.client_ip || '—' }}
        </td>
        <td class="text-xs text-fg-muted">{{ event.role || '—' }}</td>
      </tr>
    </AdminTable>

    <div class="mt-4 flex items-center justify-between text-sm text-fg-muted">
      <span>Showing {{ events.length }} of {{ total }} events</span>
      <div class="flex gap-2">
        <AppButton :disabled="page === 0" @click="turn(-1)">Previous</AppButton>
        <AppButton :disabled="(page + 1) * PAGE_SIZE >= total" @click="turn(1)">
          Next
        </AppButton>
      </div>
    </div>
  </AdminPage>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { dateTime } from '@/utils/dates';
import AdminPage from '../AdminPage.vue';
import AdminTable from '../AdminTable.vue';

/** Who signed in, or tried to, newest first. */
const emit = defineEmits(['total']);

const PAGE_SIZE = 100;
const TYPING_MS = 400;

const authStore = useAuthStore();
const events = ref([]);
const total = ref(0);
const page = ref(0);
const username = ref('');
const success = ref('');
const loading = ref(true);
const error = ref('');

const load = async () => {
  loading.value = true;
  error.value = '';
  const params = new URLSearchParams({
    limit: PAGE_SIZE,
    offset: page.value * PAGE_SIZE,
  });
  if (username.value) params.set('username', username.value);
  if (success.value) params.set('success', success.value);
  try {
    const data = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/admin/users/login-events?${params}`
    );
    events.value = data.events || [];
    total.value = data.total || 0;
    emit('total', total.value);
  } catch (err) {
    error.value = err.message || 'Failed to fetch login events';
  } finally {
    loading.value = false;
  }
};

const turn = by => {
  page.value += by;
  return load();
};
const fromFirstPage = () => {
  page.value = 0;
  return load();
};

let timer = null;
watch(username, () => {
  clearTimeout(timer);
  timer = setTimeout(fromFirstPage, TYPING_MS);
});
watch(success, fromFirstPage);
onBeforeUnmount(() => clearTimeout(timer));

onMounted(load);
defineExpose({ load });
</script>
