<template>
  <BaseProfile :title="title" @logout="emit('logout')">
    <template #profile-fields>
      <ProfileField :label="club ? 'Managing Club:' : 'Managing Team:'">
        <span
          v-if="club || team"
          class="inline-flex flex-wrap items-center gap-2 font-semibold"
        >
          <ClubLogo
            :logo-url="(club || team.club)?.logo_url"
            :name="(club || team).name"
            size="sm"
          />
          {{ (club || team).name }}
          <span v-if="(club || team).city" class="font-normal text-fg-muted">
            ({{ (club || team).city }})
          </span>
        </span>
        <span v-else class="italic text-fg-muted">
          No team or club assigned
        </span>
      </ProfileField>
    </template>

    <template #profile-sections>
      <template v-if="team || club">
        <ProfileSection title="Team Management">
          <div class="grid gap-4 sm:grid-cols-2">
            <ActionTile
              icon="👥"
              title="Team Squad"
              data-testid="open-squad"
              @click="emit('switch-tab', 'my-club')"
            >
              Manage team players and lineup
            </ActionTile>
            <ActionTile
              icon="⚽"
              title="Fixtures & Results"
              data-testid="open-fixtures"
              @click="openFixtures"
            >
              View and manage team fixtures
            </ActionTile>
          </div>
        </ProfileSection>

        <ProfileSection v-if="team" title="Quick Team Overview">
          <p class="mb-4 text-sm text-fg-muted">
            This season{{ ageGroupId ? '' : ', every age group together' }}
          </p>
          <TeamRecord :team-id="team.id" :age-group-id="ageGroupId" />
        </ProfileSection>
      </template>

      <EmptyState v-else title="No Assignment" class="mb-6">
        <p>
          You haven't been assigned to manage a team or club yet. Contact an
          administrator to get assigned.
        </p>
        <ul class="mt-3 space-y-2 text-left">
          <li>
            <strong>A specific team</strong> - Manage one team's squad,
            fixtures, and statistics
          </li>
          <li>
            <strong>An entire club</strong> - Manage all teams within a club
            organization
          </li>
        </ul>
      </EmptyState>
    </template>
  </BaseProfile>
</template>

<script setup>
import { computed } from 'vue';
import { useAuthStore } from '@/stores/auth';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import ActionTile from './ActionTile.vue';
import BaseProfile from './BaseProfile.vue';
import ProfileField from './ProfileField.vue';
import ProfileSection from './ProfileSection.vue';
import TeamRecord from './TeamRecord.vue';

const emit = defineEmits(['logout', 'switch-tab']);

const authStore = useAuthStore();
const profile = computed(() => authStore.state.profile);
const club = computed(() => profile.value?.club || null);
const team = computed(() => profile.value?.team || null);
const ageGroupId = computed(() => authStore.userAgeGroupId?.value ?? null);

const title = computed(() => {
  if (profile.value?.club_id) return 'Club Manager Dashboard';
  return team.value ? 'Team Manager Dashboard' : 'Manager Dashboard';
});

const openFixtures = () =>
  emit(
    'switch-tab',
    'scores',
    team.value && { teamId: team.value.id, ageGroupId: ageGroupId.value }
  );
</script>
