<template>
  <EmptyState v-if="authStore.state.loading" class="m-5" role="status">
    Loading your profile...
  </EmptyState>

  <EmptyState
    v-else-if="!isAuthenticated"
    class="m-5"
    title="Authentication Required"
  >
    Please log in to view your profile.
  </EmptyState>

  <EmptyState
    v-else-if="!profile"
    class="m-5"
    title="Profile Not Found"
    role="alert"
  >
    Unable to load your profile. Please try refreshing the page.
    <template #actions>
      <AppButton variant="primary" @click="refreshProfile">
        Refresh Profile
      </AppButton>
    </template>
  </EmptyState>

  <div v-else class="profile-content min-h-screen" :style="kitStyle">
    <component
      :is="view"
      @logout="emit('logout')"
      @switch-tab="(tab, filters = null) => emit('switch-tab', tab, filters)"
    />

    <div class="mt-6 space-y-6">
      <!-- For every role: preferences (SB-1286), the Android app and iPhone
           beta (SB-1957), support and blocked chat users (SB-1324) -->
      <PreferencesCard />
      <AppAccessCard />
      <SupportSafetyCard />

      <!-- Fans get this one inside FanProfile, next to Match alerts and
           Community channels (SB-1675). -->
      <NotificationsCard v-if="view !== FanProfile" />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { useClubKit } from '@/composables/useClubKit';
import { hasAnyRole } from '@/utils/roles';
import AppButton from '@/components/ui/AppButton.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import NotificationsCard from './notifications/NotificationsCard.vue';
import AdminProfile from './profiles/AdminProfile.vue';
import AppAccessCard from './profiles/AppAccessCard.vue';
import ClubManagerProfile from './profiles/ClubManagerProfile.vue';
import FanProfile from './profiles/FanProfile.vue';
import PlayerProfile from './profiles/PlayerProfile.vue';
import PreferencesCard from './profiles/PreferencesCard.vue';
import SupportSafetyCard from './profiles/SupportSafetyCard.vue';
import TeamManagerProfile from './profiles/TeamManagerProfile.vue';

const emit = defineEmits(['logout', 'switch-tab']);

// Every other role gets the fan's. Roles come in both spellings (SB-668).
const VIEWS = [
  ['admin', AdminProfile],
  ['club_manager', ClubManagerProfile],
  ['team-manager', TeamManagerProfile],
  ['team-player', PlayerProfile],
];

const authStore = useAuthStore();
const { isAuthenticated } = authStore;
const profile = computed(() => authStore.state.profile);
const view = computed(
  () =>
    VIEWS.find(([role]) => hasAnyRole([role], profile.value?.role))?.[1] ||
    FanProfile
);

// A player's and a team manager's club hangs on their team.
const { kitStyle } = useClubKit(
  () => profile.value?.club || profile.value?.team?.club || null
);

const refreshProfile = async () => {
  try {
    await authStore.fetchProfile();
  } catch (error) {
    console.error('Error refreshing profile:', error);
    authStore.setError('Failed to refresh profile');
  }
};

onMounted(() => {
  if (isAuthenticated.value && !profile.value) refreshProfile();
});
</script>
