<template>
  <div class="text-fg">
    <div class="mb-5 flex flex-wrap items-center justify-between gap-3">
      <h2 class="text-xl font-bold">User Login Activity</h2>
      <AppButton :disabled="loading" @click="refresh">
        {{ loading ? 'Loading...' : 'Refresh' }}
      </AppButton>
    </div>

    <AppSegmented
      v-model="view"
      class="mb-4"
      label="Users or login history"
      :options="views"
    />

    <AdminPage
      v-if="view === 'users'"
      testid="users"
      :loading="loading"
      loading-text="Loading users..."
      :error="error"
      :empty="users.length === 0"
      empty-text="No users found."
      @retry="load"
    >
      <UsersTable :users="users" @edit="user => (editing = user)" />
    </AdminPage>
    <LoginHistory v-else ref="history" @total="total => (events = total)" />

    <UserEditor
      v-if="editing"
      :user="editing"
      @close="editing = null"
      @saved="onChanged"
      @delete="deleting = editing"
    />
    <DeleteUserDialog
      v-if="deleting"
      :user="deleting"
      @close="deleting = null"
      @deleted="onChanged"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppSegmented from '@/components/ui/AppSegmented.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import AdminPage from './AdminPage.vue';
import DeleteUserDialog from './users/DeleteUserDialog.vue';
import LoginHistory from './users/LoginHistory.vue';
import UserEditor from './users/UserEditor.vue';
import UsersTable from './users/UsersTable.vue';

const authStore = useAuthStore();
const view = ref('users');
const history = ref(null);
const users = ref([]);
const total = ref(null);
const events = ref(null);
const loading = ref(true);
const error = ref('');
const editing = ref(null);
const deleting = ref(null);

// A count shows once it is known; "0" beforehand would be a claim.
const counted = (label, count) =>
  count === null ? label : `${label} (${count})`;
const views = computed(() => [
  { id: 'users', label: counted('Users', total.value) },
  { id: 'events', label: counted('Login History', events.value) },
]);

const load = async () => {
  loading.value = true;
  error.value = '';
  try {
    const data = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/admin/users`
    );
    users.value = data.users || [];
    total.value = data.total ?? users.value.length;
  } catch (err) {
    error.value = err.message || 'Failed to fetch users';
  } finally {
    loading.value = false;
  }
};

const refresh = () => (view.value === 'users' ? load() : history.value?.load());

const onChanged = () => {
  deleting.value = null;
  editing.value = null;
  return load();
};

onMounted(load);
</script>
