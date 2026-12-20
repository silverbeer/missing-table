<template>
  <EditAccountDialog v-if="editing" @close="editing = false" />

  <div class="mx-auto max-w-[1000px] sm:p-5">
    <ProfileHero
      :name="club?.name || 'Club'"
      :picture="club?.logo_url"
      :badges="['Club Manager']"
      :stats="stats"
    >
      <p v-if="club?.city" class="opacity-90">{{ club.city }}</p>
      <p class="text-sm opacity-90">
        {{ displayName }} | Member since
        {{ monthYear(authStore.state.profile?.created_at) }}
      </p>
      <template #actions>
        <HeroButton primary @click="goToManageClub">Manage Club</HeroButton>
        <HeroButton @click="editing = true">Edit Profile</HeroButton>
      </template>
    </ProfileHero>

    <ProfileSection title="What You Can Do">
      <p class="mb-4 text-sm text-fg-muted">
        As a club manager, you have full control over your club's teams,
        matches, and members. Click below or use the
        <strong>Manage Club</strong> tab above to access these features.
      </p>
      <div class="grid gap-4 sm:grid-cols-2">
        <ActionTile icon="📬" title="Invite Members" @click="goToManageClub">
          Invite team managers, players, and parents to join your club on
          Missing Table.
        </ActionTile>
        <ActionTile icon="⚽" title="Manage Teams" @click="goToManageClub">
          Add new teams, edit team details, and assign teams to leagues and
          divisions.
        </ActionTile>
        <ActionTile icon="📅" title="Manage Matches" @click="goToManageClub">
          Add match results, update scores, and manage your teams' match
          schedules.
        </ActionTile>
        <ActionTile icon="👥" title="Manage Players" @click="goToManageClub">
          View player squads, assign players to teams, and manage player
          information.
        </ActionTile>
      </div>
    </ProfileSection>

    <EmptyState v-if="!club" title="No Club Assigned" class="mb-6">
      You haven't been assigned to manage a club yet. Contact an administrator
      to get assigned.
    </EmptyState>

    <!-- Club-wide chat channels (SB-1605). Squad channels are set up from
         each team's page. -->
    <AppCard v-if="club?.id" class="mb-6">
      <ChannelManager
        scope-type="club"
        :club-id="club.id"
        heading="Club chat channels"
      />
    </AppCard>

    <TeamChannelsCard />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { monthYear } from '@/utils/matchSide';
import AppCard from '@/components/ui/AppCard.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import TeamChannelsCard from '@/components/notifications/TeamChannelsCard.vue';
import ChannelManager from '@/components/notifications/ChannelManager.vue';
import ActionTile from './ActionTile.vue';
import EditAccountDialog from './EditAccountDialog.vue';
import HeroButton from './HeroButton.vue';
import ProfileHero from './ProfileHero.vue';
import ProfileSection from './ProfileSection.vue';

const emit = defineEmits(['switch-tab']);

// ProfileRouter listens for things only some roles' profiles do.
defineOptions({ inheritAttrs: false });

const authStore = useAuthStore();
const clubTeams = ref([]);
const editing = ref(false);

const goToManageClub = () => emit('switch-tab', 'admin');

const club = computed(() => authStore.state.profile?.club || null);
const displayName = computed(
  () =>
    authStore.state.profile?.display_name ||
    authStore.state.profile?.username ||
    'Manager'
);
const total = key =>
  clubTeams.value.reduce((sum, team) => sum + (team[key] || 0), 0);
const stats = computed(() => [
  { label: 'Teams', value: clubTeams.value.length },
  { label: 'Matches', value: total('match_count') },
  { label: 'Players', value: total('player_count') },
]);

onMounted(async () => {
  const clubId = authStore.state.profile?.club_id;
  if (!clubId) return;
  try {
    clubTeams.value =
      (await authStore.apiRequest(
        `${getApiBaseUrl()}/api/clubs/${clubId}/teams`
      )) || [];
  } catch (error) {
    console.error('Error fetching club teams:', error);
  }
});
</script>
