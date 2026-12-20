<template>
  <div class="min-h-screen">
    <EmptyState v-if="authStore.state.loading" class="m-5" role="status">
      Loading...
    </EmptyState>

    <EmptyState
      v-else-if="!isAuthenticated"
      class="m-5"
      title="Authentication Required"
    >
      Please log in to view your team.
    </EmptyState>

    <!-- No stake in any squad -->
    <EmptyState v-else-if="!canSeeTeamPage" class="m-5" title="No Squad Access">
      The team page is available to players, team and club managers, and fans of
      a club.
    </EmptyState>

    <EmptyState v-else-if="!hasTeam" class="m-5" title="No Team Assigned">
      <p>You need to be assigned to a team to view the squad.</p>
      <p>Contact your team manager or administrator to get assigned.</p>
    </EmptyState>

    <!-- Router content -->
    <div v-else class="min-h-screen">
      <!-- Player Detail View -->
      <PlayerDetailView
        v-if="selectedPlayerId"
        :playerId="selectedPlayerId"
        @back="closePlayer"
      />

      <!-- Team Roster Page: kept mounted under a player, so Back returns to
           the same team (an admin's pick included). -->
      <TeamRosterPage
        v-show="!selectedPlayerId"
        :view="view"
        :team-id="teamId"
        :age-group-id="ageGroupId"
        @viewPlayer="handleViewPlayer"
        @navigate="$emit('navigate', $event)"
        @open-match="$emit('open-match', $event)"
      />
    </div>
  </div>
</template>

<script>
import { ref, computed, unref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { hasAnyRole, TEAM_PAGE_ROLES } from '@/utils/roles';
import EmptyState from '@/components/ui/EmptyState.vue';
import TeamRosterPage from './TeamRosterPage.vue';
import PlayerDetailView from './PlayerDetailView.vue';

export default {
  name: 'TeamRosterRouter',
  components: {
    EmptyState,
    TeamRosterPage,
    PlayerDetailView,
  },
  props: {
    // From `/my-club/players/<id>` (SB-2173); follows Back and Forward.
    playerId: { type: String, default: null },
    // What My Club shows, from its address (SB-2222).
    view: { type: String, default: 'squad' },
    teamId: { type: Number, default: null },
    ageGroupId: { type: Number, default: null },
  },
  // `player-changed`: the player opened (an id) or closed (null), for the
  // address (SB-2173).
  // `navigate`: show another view, team or age group.
  emits: ['player-changed', 'navigate', 'open-match'],
  setup(props, { emit }) {
    const authStore = useAuthStore();
    const isAuthenticated = computed(() => unref(authStore.isAuthenticated));
    const selectedPlayerId = ref(props.playerId);
    watch(
      () => props.playerId,
      id => {
        selectedPlayerId.value = id;
      }
    );

    // Get user role from profile
    const userRole = computed(() => {
      return authStore.state.profile?.role || 'team-fan';
    });

    // The same list App.vue gates the tab on. Kept in one place because these
    // two checks drifted apart once already: the tab appeared and the page
    // behind it said "Players Only" (SB-668).
    const canSeeTeamPage = computed(() =>
      hasAnyRole(TEAM_PAGE_ROLES, userRole.value)
    );

    // Admins belong to no squad and no club by design, not by omission, so
    // every affiliation check below is false for them. Without this they get
    // "No Team Assigned" and no way forward — the one role meant to see
    // everything ends up with less access than a fan (SB-792). They pick a
    // team on the page instead.
    const canBrowseAnyTeam = computed(() =>
      hasAnyRole(['admin'], userRole.value)
    );

    // A squad to show. A club manager or club fan has no team_id and no player
    // history, but belongs to a club — TeamRosterPage resolves a team from it,
    // so requiring a team here would lock them out of a page built for them.
    const hasTeam = computed(() => {
      if (canBrowseAnyTeam.value) return true;
      const profile = authStore.state.profile;
      return (
        !!profile?.team_id ||
        profile?.current_teams?.length > 0 ||
        !!profile?.club_id
      );
    });

    // Handle clicking on a player card
    const handleViewPlayer = player => {
      selectedPlayerId.value = player.id;
      emit('player-changed', player.id);
    };

    const closePlayer = () => {
      selectedPlayerId.value = null;
      emit('player-changed', null);
    };

    return {
      authStore,
      isAuthenticated,
      selectedPlayerId,
      closePlayer,
      userRole,
      canSeeTeamPage,
      canBrowseAnyTeam,
      hasTeam,
      handleViewPlayer,
    };
  },
};
</script>
