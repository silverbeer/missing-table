<template>
  <EditAccountDialog v-if="editing" @close="editing = false" />

  <div class="mx-auto max-w-[900px] sm:p-5">
    <ProfileHero
      :name="club?.name || 'League Fan'"
      :picture="club?.logo_url"
      :placeholder="club ? null : '⚽'"
      :badges="[club ? 'Club Fan' : 'Fan']"
      :stats="stats"
    >
      <p v-if="club?.city" class="text-sm opacity-90">{{ club.city }}</p>
      <p class="text-sm opacity-90">
        {{ displayName }} | Member since
        {{ monthYear(authStore.state.profile?.created_at) }}
      </p>
      <template #actions>
        <HeroButton primary @click="editing = true">Edit Profile</HeroButton>
      </template>
    </ProfileHero>

    <!-- SB-1675: alerts, notification settings and chat channels sit together -->
    <MatchAlertsCard />
    <NotificationsCard :show-follows="false" />
    <TeamChannelsCard class="mb-6" />

    <ProfileSection
      v-if="club && groupedTeams.length > 0"
      :title="`${club.name} Teams`"
      data-testid="club-teams"
    >
      <ClubTeamLines
        :groups="groupedTeams"
        @navigate="(tab, filters) => emit('switch-tab', tab, filters)"
      />
    </ProfileSection>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { useTeamFollows } from '@/composables/useTeamFollows';
import { groupClubTeams } from '@/utils/clubSquads';
import { monthYear } from '@/utils/matchSide';
import TeamChannelsCard from '@/components/notifications/TeamChannelsCard.vue';
import NotificationsCard from '@/components/notifications/NotificationsCard.vue';
import ClubTeamLines from './ClubTeamLines.vue';
import EditAccountDialog from './EditAccountDialog.vue';
import HeroButton from './HeroButton.vue';
import MatchAlertsCard from './MatchAlertsCard.vue';
import ProfileHero from './ProfileHero.vue';
import ProfileSection from './ProfileSection.vue';

const emit = defineEmits(['switch-tab']);

// ProfileRouter listens for things only some roles' profiles do.
defineOptions({ inheritAttrs: false });

const authStore = useAuthStore();
const { follows, ensureLoaded: ensureFollowsLoaded } = useTeamFollows();
const club = ref(null);
const clubTeams = ref([]);
const editing = ref(false);

const displayName = computed(
  () =>
    authStore.state.profile?.display_name ||
    authStore.state.profile?.username ||
    'Fan'
);
const stats = computed(() => [
  {
    label: club.value ? 'Club Teams' : 'Teams',
    value: clubTeams.value.length || '—',
  },
  {
    label: 'Alerts',
    value: follows.value.length,
    testid: 'following-count',
  },
]);
const groupedTeams = computed(() => groupClubTeams(clubTeams.value));

onMounted(async () => {
  ensureFollowsLoaded();
  const clubId = authStore.state.profile?.club_id;
  if (!clubId) return;
  try {
    const url = `${getApiBaseUrl()}/api/clubs/${clubId}`;
    club.value = await authStore.apiRequest(url);
    if (club.value) {
      clubTeams.value = (await authStore.apiRequest(`${url}/teams`)) || [];
    }
  } catch (error) {
    console.error('Error fetching club:', error);
  }
});
</script>
