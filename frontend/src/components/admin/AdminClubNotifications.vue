<template>
  <div data-testid="admin-club-notifications">
    <div class="flex justify-between items-center gap-3 flex-wrap mb-6">
      <h2 class="text-xl font-bold text-fg">Live Match Notifications</h2>
      <AppSegmented
        v-if="isAdmin"
        v-model="scope"
        :options="scopeTabs"
        label="Which matches"
        data-testid="admin-notifications-scope"
      />
    </div>

    <ChannelManager
      v-if="isAdmin && scope === 'global'"
      scope-type="global"
      heading="Every match"
    />

    <template v-else>
      <!-- Admins pick a club; club_managers are auto-scoped to their own -->
      <div v-if="isAdmin" class="flex items-center gap-3 mb-4">
        <label class="text-sm text-fg-muted" for="club-picker">Club:</label>
        <ClubCombobox
          v-model="selectedClubId"
          :clubs="clubs"
          label="Club"
          input-id="club-picker"
          placeholder="Search for a club…"
          class="w-full max-w-sm"
          data-testid="admin-notifications-club-picker"
        />
      </div>

      <div v-if="loadingClubs" class="text-sm text-fg-muted">
        Loading clubs…
      </div>

      <AppNotice
        v-else-if="!isAdmin && !selectedClubId"
        tone="warning"
        data-testid="no-club-assigned"
      >
        No club is assigned to your account. Contact an administrator to have
        one assigned before configuring notifications.
      </AppNotice>

      <div v-else-if="selectedClubId">
        <ChannelManager scope-type="club" :club-id="selectedClubId" />
        <p class="text-sm text-fg-muted mt-4">
          Squad channels (one age group) are set up from that team's page.
        </p>
      </div>

      <div v-else class="text-sm text-fg-muted" data-testid="no-club-selected">
        Select a club to configure its notification channels.
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSegmented from '@/components/ui/AppSegmented.vue';
import ClubCombobox from '@/components/ui/ClubCombobox.vue';
import ChannelManager from '@/components/notifications/ChannelManager.vue';

const authStore = useAuthStore();

const isAdmin = computed(() => authStore.isAdmin.value);
const ownClubId = computed(() => authStore.state.profile?.club_id ?? null);

const clubs = ref([]);
const loadingClubs = ref(false);
const selectedClubId = ref(null);

const scopeTabs = [
  {
    id: 'club',
    label: 'One club',
    attrs: { 'data-testid': 'scope-club' },
  },
  {
    id: 'global',
    label: 'Every match',
    attrs: { 'data-testid': 'scope-global' },
  },
];
const scope = ref('club');

const fetchClubs = async () => {
  loadingClubs.value = true;
  try {
    const resp = await fetch(`${getApiBaseUrl()}/api/clubs`, {
      headers: authStore.getAuthHeaders(),
    });
    if (resp.ok) {
      clubs.value = await resp.json();
    }
  } finally {
    loadingClubs.value = false;
  }
};

onMounted(async () => {
  if (isAdmin.value) {
    await fetchClubs();
  } else {
    selectedClubId.value = ownClubId.value;
  }
});
</script>
