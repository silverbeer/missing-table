<template>
  <BaseProfile :title="dashboardTitle" @logout="$emit('logout')">
    <template #profile-fields>
      <!-- Club-level Management -->
      <div v-if="authStore.state.profile.club" class="info-group">
        <label>Managing Club:</label>
        <span
          class="club-name"
          style="display: inline-flex; align-items: center; gap: 6px"
        >
          <ClubLogo
            :logo-url="authStore.state.profile.club.logo_url"
            :name="authStore.state.profile.club.name"
            size="sm"
          />
          {{ authStore.state.profile.club.name }}
          <span class="club-location"
            >({{ authStore.state.profile.club.city }})</span
          >
          <span class="club-badge">All Teams</span>
        </span>
      </div>

      <!-- Team-level Management -->
      <div v-else-if="authStore.state.profile.team" class="info-group">
        <label>Managing Team:</label>
        <span
          class="team-name"
          style="display: inline-flex; align-items: center; gap: 6px"
        >
          <ClubLogo
            :logo-url="authStore.state.profile.team.club?.logo_url"
            :name="authStore.state.profile.team.name"
            size="sm"
          />
          {{ authStore.state.profile.team.name }}
          <span v-if="authStore.state.profile.team.city">
            ({{ authStore.state.profile.team.city }})
          </span>
        </span>
      </div>

      <!-- No Assignment -->
      <div v-else class="info-group">
        <label>Assignment:</label>
        <span class="no-team">No team or club assigned</span>
      </div>
    </template>

    <template #profile-sections>
      <!-- Team Selection -->
      <div v-if="isEditing" class="team-selection-section">
        <h3>Team Assignment</h3>
        <div class="team-selector">
          <label for="teamSelect">Select Team to Manage:</label>
          <select
            id="teamSelect"
            v-model="editForm.team_id"
            class="team-select"
          >
            <option value="">No team</option>
            <option v-for="team in teams" :key="team.id" :value="team.id">
              {{ team.name }} ({{ team.city }})
            </option>
          </select>
        </div>
      </div>

      <!-- Team Management Section (shows for both club and team managers) -->
      <div
        v-if="authStore.state.profile.team || authStore.state.profile.club"
        class="team-management"
      >
        <h3>Team Management</h3>
        <div class="management-grid">
          <div class="management-card" @click="showPlayers = !showPlayers">
            <div class="card-icon">👥</div>
            <h4>Team Roster</h4>
            <p>Manage team players and lineup</p>
            <div class="card-stat">{{ playerCount }} players</div>
          </div>

          <div class="management-card" @click="showGames = !showGames">
            <div class="card-icon">⚽</div>
            <h4>Fixtures & Results</h4>
            <p>View and manage team fixtures</p>
            <div class="card-stat">{{ gameCount }} matches</div>
          </div>

          <div class="management-card">
            <div class="card-icon">📊</div>
            <h4>Team Statistics</h4>
            <p>View team performance data</p>
            <div class="card-stat">Season stats</div>
          </div>

          <div class="management-card">
            <div class="card-icon">📅</div>
            <h4>Practice Schedule</h4>
            <p>Manage practice sessions</p>
            <div class="card-stat">Schedule training</div>
          </div>
        </div>
      </div>

      <!-- Players Section -->
      <div
        v-if="showPlayers && authStore.state.profile.team"
        class="players-section"
      >
        <div class="section-header">
          <h3>Team Roster</h3>
          <button @click="showPlayers = false" class="close-btn">×</button>
        </div>

        <div v-if="loadingPlayers" class="loading">Loading players...</div>
        <div v-else class="players-grid">
          <div
            v-for="player in teamPlayers"
            :key="player.id"
            class="player-card"
          >
            <div class="player-avatar">
              {{ getInitials(player.display_name || player.email) }}
            </div>
            <div class="player-details">
              <h4>{{ player.display_name || 'No name' }}</h4>
              <p class="player-email">{{ player.email }}</p>
              <span class="player-status active">Active Player</span>
            </div>
            <div class="player-actions">
              <button class="action-btn">Contact</button>
            </div>
          </div>
        </div>
      </div>

      <!-- Games Section -->
      <div
        v-if="showGames && authStore.state.profile.team"
        class="games-section"
      >
        <div class="section-header">
          <h3>Fixtures & Results</h3>
          <button @click="showGames = false" class="close-btn">×</button>
        </div>

        <div v-if="loadingGames" class="loading">Loading fixtures...</div>
        <div v-else class="games-list">
          <div v-for="game in teamGames" :key="game.id" class="game-card">
            <div class="game-date">
              {{ formatGameDate(game.game_date) }}
            </div>
            <div class="game-teams">
              <span class="team-name">{{ game.home_team_name }}</span>
              <span class="vs">vs</span>
              <span class="team-name">{{ game.away_team_name }}</span>
            </div>
            <div class="game-score">
              <span v-if="game.home_score !== null">
                {{ game.home_score }} - {{ game.away_score }}
              </span>
              <span v-else class="scheduled">Scheduled</span>
            </div>
            <div class="game-type">
              {{ game.game_type_name }}
            </div>
          </div>
        </div>
      </div>

      <!-- Team Quick Stats -->
      <div v-if="authStore.state.profile.team" class="team-stats">
        <h3>Quick Team Overview</h3>
        <div class="stats-grid">
          <div class="stat-item">
            <div class="stat-number">{{ teamGames.length }}</div>
            <div class="stat-label">Total Matches</div>
          </div>
          <div class="stat-item">
            <div class="stat-number">{{ wins }}</div>
            <div class="stat-label">Wins</div>
          </div>
          <div class="stat-item">
            <div class="stat-number">{{ draws }}</div>
            <div class="stat-label">Draws</div>
          </div>
          <div class="stat-item">
            <div class="stat-number">{{ losses }}</div>
            <div class="stat-label">Losses</div>
          </div>
        </div>
      </div>

      <!-- No Team or Club Assigned Message -->
      <div
        v-if="!authStore.state.profile.team && !authStore.state.profile.club"
        class="no-team-section"
      >
        <div class="no-team-message">
          <h3>No Assignment</h3>
          <p>
            You haven't been assigned to manage a team or club yet. Contact an
            administrator to get assigned.
          </p>
          <div class="contact-admin">
            <p>You can be assigned to:</p>
            <ul>
              <li>
                <strong>A specific team</strong> - Manage one team's roster,
                fixtures, and statistics
              </li>
              <li>
                <strong>An entire club</strong> - Manage all teams within a club
                organization
              </li>
            </ul>
          </div>
        </div>
      </div>
    </template>
  </BaseProfile>
</template>

<script>
import { ref, computed, onMounted, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import BaseProfile from './BaseProfile.vue';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import { getApiBaseUrl } from '../../config/api';

export default {
  name: 'TeamManagerProfile',
  components: {
    BaseProfile,
    ClubLogo,
  },
  emits: ['logout'],
  setup() {
    const authStore = useAuthStore();
    const teams = ref([]);
    const clubTeams = ref([]); // Teams in the managed club
    const teamPlayers = ref([]);
    const teamGames = ref([]);
    const showPlayers = ref(false);
    const showGames = ref(false);
    const loadingPlayers = ref(false);
    const loadingGames = ref(false);
    const isEditing = ref(false);

    const editForm = ref({
      team_id: null,
    });

    // Computed: Is this a club manager or team manager?
    const isClubManager = computed(() => !!authStore.state.profile?.club_id);
    const isTeamManager = computed(() => !!authStore.state.profile?.team_id);

    // Computed: Dynamic dashboard title
    const dashboardTitle = computed(() => {
      if (isClubManager.value) {
        return 'Club Manager Dashboard';
      } else if (isTeamManager.value) {
        return 'Team Manager Dashboard';
      }
      return 'Manager Dashboard';
    });

    // Computed: List of teams this manager is responsible for
    const managedTeams = computed(() => {
      if (isClubManager.value) {
        return clubTeams.value; // All teams in the club
      } else if (isTeamManager.value && authStore.state.profile?.team) {
        return [authStore.state.profile.team]; // Just the one team
      }
      return [];
    });

    // Computed: Total counts across all managed teams
    const playerCount = computed(() => teamPlayers.value.length);
    const gameCount = computed(() => teamGames.value.length);

    const wins = computed(() => {
      return teamGames.value.filter(game => {
        const teamId = authStore.state.profile?.team?.id;
        if (!teamId || game.home_score === null) return false;

        if (game.home_team_id === teamId) {
          return game.home_score > game.away_score;
        } else {
          return game.away_score > game.home_score;
        }
      }).length;
    });

    const draws = computed(() => {
      return teamGames.value.filter(game => {
        return game.home_score !== null && game.home_score === game.away_score;
      }).length;
    });

    const losses = computed(() => {
      return teamGames.value.filter(game => {
        const teamId = authStore.state.profile?.team?.id;
        if (!teamId || game.home_score === null) return false;

        if (game.home_team_id === teamId) {
          return game.home_score < game.away_score;
        } else {
          return game.away_score < game.home_score;
        }
      }).length;
    });

    const fetchTeams = async () => {
      try {
        const response = await fetch(`${getApiBaseUrl()}/api/teams`);
        if (response.ok) {
          teams.value = await response.json();
        }
      } catch (error) {
        console.error('Error fetching teams:', error);
      }
    };

    const fetchClubTeams = async () => {
      const clubId = authStore.state.profile?.club_id;
      if (!clubId) return;

      try {
        const response = await fetch(
          `${getApiBaseUrl()}/api/clubs/${clubId}/teams`
        );
        if (response.ok) {
          clubTeams.value = await response.json();
        }
      } catch (error) {
        console.error('Error fetching club teams:', error);
      }
    };

    const fetchTeamPlayers = async () => {
      const teamId = authStore.state.profile?.team?.id;
      if (!teamId) return;

      try {
        loadingPlayers.value = true;
        const response = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/auth/users`
        );
        teamPlayers.value = response.filter(
          user => user.team_id === teamId && user.role === 'team-player'
        );
      } catch (error) {
        console.error('Error fetching team players:', error);
      } finally {
        loadingPlayers.value = false;
      }
    };

    const fetchTeamGames = async () => {
      const teamId = authStore.state.profile?.team?.id;
      if (!teamId) return;

      try {
        loadingGames.value = true;
        const response = await fetch(
          `${getApiBaseUrl()}/api/matches/team/${teamId}`
        );
        if (response.ok) {
          teamGames.value = await response.json();
        }
      } catch (error) {
        console.error('Error fetching team games:', error);
      } finally {
        loadingGames.value = false;
      }
    };

    const formatGameDate = dateString => {
      const date = new Date(dateString);
      return date.toLocaleDateString('en-US', {
        weekday: 'short',
        month: 'short',
        day: 'numeric',
      });
    };

    const getInitials = name => {
      if (!name) return '?';
      return name
        .split(' ')
        .map(n => n[0])
        .join('')
        .toUpperCase()
        .slice(0, 2);
    };

    // Watch for team or club changes
    watch(
      () => [authStore.state.profile?.team, authStore.state.profile?.club],
      async ([newTeam, newClub]) => {
        if (newClub) {
          // Club manager: fetch all teams in club
          await fetchClubTeams();
        }
        if (newTeam || newClub) {
          // Fetch players and games (will be updated to handle club managers)
          await Promise.all([fetchTeamPlayers(), fetchTeamGames()]);
        }
      },
      { immediate: true }
    );

    onMounted(() => {
      fetchTeams();
    });

    return {
      authStore,
      teams,
      clubTeams,
      teamPlayers,
      teamGames,
      showPlayers,
      showGames,
      loadingPlayers,
      loadingGames,
      isEditing,
      editForm,
      isClubManager,
      isTeamManager,
      dashboardTitle,
      managedTeams,
      playerCount,
      gameCount,
      wins,
      draws,
      losses,
      fetchTeamPlayers,
      fetchTeamGames,
      fetchClubTeams,
      formatGameDate,
      getInitials,
    };
  },
};
</script>

<style scoped>
.team-name {
  color: #059669;
  font-weight: 600;
}

.club-name {
  color: #2563eb;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 8px;
}

.club-location {
  color: rgb(var(--color-fg-muted));
  font-weight: 400;
  font-size: 0.9em;
}

.club-badge {
  background-color: #dbeafe;
  color: #1e40af;
  padding: 2px 8px;
  border-radius: 12px;
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
}

.no-team {
  color: #dc2626;
  font-style: italic;
}

.team-selection-section {
  background-color: rgb(var(--color-surface-alt));
  padding: 20px;
  border-radius: 8px;
  margin-bottom: 20px;
  border: 1px solid rgb(var(--color-line));
}

.team-selector label {
  display: block;
  font-weight: 600;
  margin-bottom: 10px;
  color: rgb(var(--color-fg));
}

.team-select {
  width: 100%;
  padding: 10px;
  border: 1px solid rgb(var(--color-line));
  border-radius: 4px;
  font-size: 14px;
  background-color: rgb(var(--color-card));
  color: rgb(var(--color-fg));
}

.team-management {
  background-color: rgb(var(--color-surface-alt));
  padding: 20px;
  border-radius: 8px;
  margin-bottom: 20px;
}

.management-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 15px;
}

.management-card {
  background: rgb(var(--color-card));
  padding: 20px;
  border-radius: 8px;
  border: 1px solid rgb(var(--color-line));
  cursor: pointer;
  transition: all 0.2s ease;
  text-align: center;
}

.management-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
  border-color: #059669;
}

.card-icon {
  font-size: 24px;
  margin-bottom: 10px;
}

.management-card h4 {
  color: rgb(var(--color-fg));
  margin: 10px 0 5px 0;
  font-size: 16px;
}

.management-card p {
  color: rgb(var(--color-fg-muted));
  font-size: 14px;
  margin: 0 0 10px 0;
}

.card-stat {
  color: #059669;
  font-weight: 600;
  font-size: 12px;
}

.players-section,
.games-section {
  background-color: rgb(var(--color-card));
  border: 1px solid rgb(var(--color-line));
  border-radius: 8px;
  margin-bottom: 20px;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px;
  border-bottom: 1px solid rgb(var(--color-line));
}

.close-btn {
  background: none;
  border: none;
  font-size: 24px;
  color: rgb(var(--color-fg-muted));
  cursor: pointer;
  padding: 0;
  width: 30px;
  height: 30px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.close-btn:hover {
  color: #dc2626;
}

.players-grid {
  padding: 20px;
  display: grid;
  gap: 15px;
}

.player-card {
  display: flex;
  align-items: center;
  padding: 15px;
  background-color: rgb(var(--color-surface-alt));
  border-radius: 8px;
  border: 1px solid rgb(var(--color-line));
}

.player-avatar {
  width: 45px;
  height: 45px;
  background-color: #059669;
  color: white;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: bold;
  margin-right: 15px;
}

.player-details {
  flex: 1;
}

.player-details h4 {
  margin: 0 0 5px 0;
  color: rgb(var(--color-fg));
}

.player-email {
  color: rgb(var(--color-fg-muted));
  font-size: 14px;
  margin: 0 0 5px 0;
}

.player-status {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 12px;
  background-color: #d1fae5;
  color: #059669;
}

.action-btn {
  background-color: #059669;
  color: white;
  padding: 6px 12px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
}

.games-list {
  padding: 20px;
}

.game-card {
  display: grid;
  grid-template-columns: 120px 1fr 120px 100px;
  gap: 15px;
  align-items: center;
  padding: 15px;
  background-color: rgb(var(--color-surface-alt));
  border-radius: 8px;
  border: 1px solid rgb(var(--color-line));
  margin-bottom: 10px;
}

.game-date {
  font-weight: 600;
  color: rgb(var(--color-fg));
  font-size: 14px;
}

.game-teams {
  display: flex;
  align-items: center;
  gap: 10px;
}

.vs {
  color: rgb(var(--color-fg-muted));
  font-size: 12px;
}

.game-score {
  text-align: center;
  font-weight: 600;
}

.scheduled {
  color: #f59e0b;
  font-size: 12px;
}

.game-type {
  text-align: center;
  font-size: 12px;
  color: rgb(var(--color-fg-muted));
}

.team-stats {
  background-color: #ecfdf5;
  padding: 20px;
  border-radius: 8px;
  border: 1px solid #a7f3d0;
}

.team-stats h3 {
  color: #047857;
  margin-bottom: 15px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(100px, 1fr));
  gap: 15px;
}

.stat-item {
  text-align: center;
  background: rgb(var(--color-card));
  padding: 15px;
  border-radius: 6px;
}

.stat-number {
  font-size: 24px;
  font-weight: bold;
  color: #047857;
  margin-bottom: 5px;
}

.stat-label {
  color: rgb(var(--color-fg-muted));
  font-size: 12px;
  text-transform: uppercase;
}

.no-team-section {
  background-color: #fef2f2;
  padding: 30px;
  border-radius: 8px;
  border: 1px solid #fecaca;
  text-align: center;
}

.no-team-message h3 {
  color: #dc2626;
  margin-bottom: 15px;
}

.no-team-message p {
  color: rgb(var(--color-fg-muted));
  margin-bottom: 20px;
}

.contact-admin {
  background: rgb(var(--color-card));
  padding: 20px;
  border-radius: 6px;
  text-align: left;
}

.contact-admin ul {
  color: rgb(var(--color-fg));
  margin: 10px 0 0 20px;
}

.contact-admin li {
  margin-bottom: 5px;
}
</style>
