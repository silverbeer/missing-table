<template>
  <div class="space-y-6" data-testid="admin-invites">
    <section data-testid="create-invite-section">
      <h2 class="mb-5 text-xl font-bold text-fg">Invite Management</h2>
      <h3 class="mb-3 text-lg font-semibold text-fg">Create New Invite</h3>
      <InviteForm
        v-bind="reference"
        :prefill="prefill"
        @created="onCreated"
        @unlinked="emit('prefill-done')"
      />
      <InviteCreated
        v-if="created"
        :invite="created"
        :teams="reference.teams"
        :clubs="reference.clubs"
        :age-groups="reference.ageGroups"
        class="mt-4"
      />
    </section>

    <AdminPage
      title="Existing Invites"
      testid="invites"
      class="border-t border-line pt-6"
      data-testid="existing-invites-section"
      :loading="loading"
      loading-text="Loading invites..."
      :error="error"
      :empty="invites.length === 0"
      empty-text="No invites found"
      @retry="load"
    >
      <template #actions>
        <AppSelect
          v-model="status"
          aria-label="Status"
          data-testid="invite-status-filter"
        >
          <option value="">All Invites</option>
          <option value="pending">Pending</option>
          <option value="used">Used</option>
          <option value="expired">Expired</option>
          <option value="cancelled">Cancelled</option>
        </AppSelect>
      </template>

      <InviteList
        :invites="invites"
        :busy-id="busyId"
        :is-admin="isAdmin"
        @view="invite => (selectedId = invite.id)"
        @resend="resend"
        @cancel="cancel"
        @retry-testflight="retryTestflight"
      />
    </AdminPage>

    <InviteDetailDialog
      v-if="selected"
      :invite="selected"
      :busy="busyId === selected.id"
      :is-admin="isAdmin"
      @close="selectedId = null"
      @resend="resend(selected)"
      @cancel="cancelSelected"
      @retry-testflight="retryTestflight(selected)"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { useInvites } from '@/composables/useInvites';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import AdminPage from './AdminPage.vue';
import InviteCreated from './invites/InviteCreated.vue';
import InviteDetailDialog from './invites/InviteDetailDialog.vue';
import InviteForm from './invites/InviteForm.vue';
import InviteList from './invites/InviteList.vue';

defineProps({
  // From an invite request (SB-1312): { request: {id, name, email}, form }
  prefill: { type: Object, default: null },
});
const emit = defineEmits(['prefill-done']);

const authStore = useAuthStore();
const isAdmin = computed(() => authStore.userRole.value === 'admin');

const {
  invites,
  status,
  loading,
  error,
  busyId,
  load,
  reload,
  cancel,
  resend,
  retryTestflight,
} = useInvites();

const reference = reactive({
  teams: [],
  clubs: [],
  ageGroups: [],
  seasons: [],
});
const loadReference = () =>
  Promise.all(
    Object.entries({
      teams: '/api/teams',
      clubs: '/api/clubs',
      ageGroups: '/api/age-groups',
      seasons: '/api/seasons',
    }).map(async ([key, path]) => {
      try {
        reference[key] =
          (await authStore.apiRequest(`${getApiBaseUrl()}${path}`)) || [];
      } catch (err) {
        console.error(`Error fetching ${path}:`, err);
      }
    })
  );

const created = ref(null);
const onCreated = invite => {
  created.value = invite;
  reload();
};

// By id, so the dialog follows the list when an invite is resent.
const selectedId = ref(null);
const selected = computed(() =>
  invites.value.find(invite => invite.id === selectedId.value)
);
const cancelSelected = async () => {
  if (await cancel(selected.value)) selectedId.value = null;
};

onMounted(() => Promise.all([loadReference(), load()]));
</script>
