<template>
  <!-- Edit Profile Modal -->
  <div
    v-if="showEditProfile"
    class="modal-overlay"
    @click.self="showEditProfile = false"
  >
    <div class="edit-modal">
      <div class="modal-header">
        <h3>Edit Profile</h3>
        <button class="close-btn" @click="showEditProfile = false">
          &times;
        </button>
      </div>
      <div class="modal-body">
        <div class="form-group">
          <label>Display Name</label>
          <input
            v-model="editForm.display_name"
            type="text"
            placeholder="Your display name"
          />
        </div>
        <div class="form-group">
          <label>Email</label>
          <input
            v-model="editForm.email"
            type="email"
            placeholder="your@email.com"
          />
        </div>
      </div>
      <div class="modal-footer">
        <button class="cancel-btn" @click="showEditProfile = false">
          Cancel
        </button>
        <button class="save-btn" @click="saveProfile" :disabled="saving">
          {{ saving ? 'Saving...' : 'Save Changes' }}
        </button>
      </div>
    </div>
  </div>

  <!-- Squad Picker Modal (SB-1608): any squads in the fan's own club -->
  <div
    v-if="showSquadPicker"
    class="modal-overlay"
    data-testid="squad-picker"
    @click.self="closeSquadPicker"
  >
    <div class="edit-modal">
      <div class="modal-header">
        <h3>Choose your squads</h3>
        <button class="close-btn" @click="closeSquadPicker">&times;</button>
      </div>
      <div class="modal-body">
        <p class="my-team-hint">
          Get match alerts for any squads in your club. This doesn't change your
          team or which chat channels you can join.
        </p>
        <fieldset
          v-for="group in squadGroups"
          :key="group.league"
          class="squad-group"
        >
          <legend>{{ group.league }}</legend>
          <label
            v-for="o in group.options"
            :key="squadKey(o.team_id, o.age_group.id)"
            class="squad-option"
          >
            <input
              type="checkbox"
              :checked="selectedSquads.has(squadKey(o.team_id, o.age_group.id))"
              :data-testid="`squad-${o.team_id}-${o.age_group.id}`"
              @change="toggleSquad(o)"
            />
            <span>{{ squadOptionLabel(o) }}</span>
          </label>
        </fieldset>
        <p
          v-if="squadSaveError"
          class="team-error"
          data-testid="squad-save-error"
        >
          {{ squadSaveError }}
        </p>
      </div>
      <div class="modal-footer">
        <button class="cancel-btn" @click="closeSquadPicker">Cancel</button>
        <button
          class="save-btn"
          data-testid="save-squads"
          :disabled="squadSaving"
          @click="saveSquads"
        >
          {{ squadSaving ? 'Saving...' : 'Save' }}
        </button>
      </div>
    </div>
  </div>

  <div class="fan-dashboard">
    <!-- Hero Card with Club/League Info -->
    <div class="hero-card" :style="heroCardStyle">
      <div class="hero-logo">
        <img
          v-if="club?.logo_url"
          :src="club.logo_url"
          :alt="club.name"
          class="club-logo-img"
        />
        <div v-else-if="club" class="club-logo-placeholder">
          <span>{{ (club?.name || 'C').charAt(0).toUpperCase() }}</span>
        </div>
        <div v-else class="league-logo-placeholder">
          <span>⚽</span>
        </div>
      </div>
      <div class="hero-info">
        <div class="club-name-row">
          <h2 class="club-name">{{ club?.name || 'League Fan' }}</h2>
          <span class="role-badge">{{ club ? 'Club Fan' : 'Fan' }}</span>
        </div>

        <div v-if="club?.city" class="location-line">{{ club.city }}</div>

        <div class="fan-info">
          <span class="fan-name">{{ displayName }}</span>
          <span class="separator">|</span>
          <span class="member-since">
            Member since {{ formatDate(authStore.state.profile?.created_at) }}
          </span>
        </div>

        <div class="hero-stats">
          <div class="hero-stat">
            <span class="stat-number">{{ clubTeams.length || '—' }}</span>
            <span class="stat-label">{{ club ? 'Club Teams' : 'Teams' }}</span>
          </div>
          <div class="hero-stat">
            <span class="stat-number">{{ upcomingMatchCount }}</span>
            <span class="stat-label">Upcoming</span>
          </div>
          <div class="hero-stat">
            <span class="stat-number" data-testid="following-count">{{
              follows.length
            }}</span>
            <span class="stat-label">Alerts</span>
          </div>
        </div>

        <div class="hero-actions">
          <button class="action-btn primary" @click="openEditProfile">
            Edit Profile
          </button>
        </div>
        <LiveUpdatesTeaser variant="hero" />
      </div>
    </div>

    <!-- Match alerts (SB-1608, SB-1618): the squads a fan gets alerts for,
         from their own club (picker) or any club (Follow buttons). The team a
         manager assigned is shown apart and never changed here; chat channels
         are a separate card. Following nothing is normal, so it prompts. -->
    <div v-if="teamOptions" class="my-team-section" data-testid="my-team-card">
      <h3>Match alerts</h3>
      <p class="my-team-hint">
        Get notified about kickoffs, goals and final scores for the squads you
        pick.
      </p>
      <p
        v-if="deviceStep !== 'done' && deviceStep !== 'follow'"
        class="device-line"
        data-testid="alerts-device-off"
      >
        <template v-if="deviceStep === 'unsupported'">
          This browser can't show alerts.
        </template>
        <template v-else>
          Alerts aren't on for this device yet.
          <button class="link-btn" @click="openSetupGuide('profile')">
            Turn on
          </button>
        </template>
      </p>
      <p v-if="currentOption" class="assigned-team" data-testid="assigned-team">
        Your team: <strong>{{ optionLabel(currentOption) }}</strong>
        <span class="assigned-note">set by your team manager</span>
      </p>

      <h4 class="alerts-group">Your club</h4>
      <p v-if="teamOptions.status === 'no_club'" data-testid="my-team-no-club">
        Your account isn't linked to a club yet
      </p>
      <template v-else>
        <ul
          v-if="clubAlerts.length"
          class="squad-chips"
          data-testid="followed-squads"
        >
          <li v-for="chip in clubAlerts" :key="chip.key" class="squad-chip">
            <span>{{ chip.label }}</span>
            <button
              class="chip-remove"
              :aria-label="`Stop alerts for ${chip.label}`"
              :data-testid="`remove-${chip.key}`"
              @click="stopAlerts(chip)"
            >
              &times;
            </button>
          </li>
        </ul>
        <p v-else class="my-team-hint" data-testid="my-team-prompt">
          Choose the squads in your club you want match alerts for.
        </p>
        <button
          class="action-btn my-team-pick-btn"
          data-testid="choose-squads"
          @click="openSquadPicker"
        >
          {{ clubAlerts.length ? 'Change squads' : 'Choose squads' }}
        </button>
      </template>

      <h4 class="alerts-group">Other teams</h4>
      <ul
        v-if="otherAlerts.length"
        class="squad-chips"
        data-testid="other-alerts"
      >
        <li v-for="chip in otherAlerts" :key="chip.key" class="squad-chip">
          <span>{{ chip.label }}</span>
          <button
            class="chip-remove"
            :aria-label="`Stop alerts for ${chip.label}`"
            :data-testid="`remove-${chip.key}`"
            @click="stopAlerts(chip)"
          >
            &times;
          </button>
        </li>
      </ul>
      <p class="my-team-hint" data-testid="other-alerts-hint">
        Follow any team from its page on the Fixtures tab.
      </p>
      <p
        v-if="squadSaveError && !showSquadPicker"
        class="team-error"
        data-testid="team-card-error"
      >
        {{ squadSaveError }}
      </p>
    </div>

    <!-- SB-1675: alerts, notification settings and chat channels sit together -->
    <NotificationsCard :show-follows="false" />
    <TeamChannelsCard />

    <!-- Upcoming Matches -->
    <div v-if="upcomingMatches.length > 0" class="upcoming-section">
      <h3>Upcoming Matches</h3>
      <div class="matches-list">
        <div
          v-for="match in upcomingMatches.slice(0, 5)"
          :key="match.id"
          class="match-card"
        >
          <div class="match-date">
            {{ formatMatchDate(match.game_date) }}
          </div>
          <div class="match-teams">
            <span class="home-team">{{ match.home_team_name }}</span>
            <span class="vs">vs</span>
            <span class="away-team">{{ match.away_team_name }}</span>
          </div>
          <div class="match-type">{{ match.match_type_name || 'League' }}</div>
        </div>
      </div>
    </div>

    <!-- Club Teams: one line per league · division, age groups as chips (SB-1675) -->
    <div
      v-if="club && groupedTeams.length > 0"
      class="club-teams-section"
      :style="clubTeamsStyle"
      data-testid="club-teams"
    >
      <h3>{{ club.name }} Teams</h3>
      <ul class="team-lines">
        <template v-for="league in groupedTeams" :key="league.id">
          <li
            v-for="division in league.divisions"
            :key="`${league.id}-${division.id}`"
            class="team-line"
            data-testid="club-team-line"
          >
            <span class="line-label">
              <strong>{{ league.name }}</strong> · {{ division.name }}
            </span>
            <div class="age-chips">
              <button
                v-for="ageGroup in division.ageGroups"
                :key="ageGroup.id"
                type="button"
                :class="[
                  'age-chip',
                  { active: isPicked(league, division, ageGroup) },
                ]"
                :aria-expanded="isPicked(league, division, ageGroup)"
                data-testid="age-chip"
                @click="pickSquad(league, division, ageGroup)"
              >
                {{ ageGroup.name }}
              </button>
            </div>
            <div
              v-if="picked && picked.key === lineKey(league, division)"
              class="chip-actions"
              data-testid="squad-actions"
            >
              <span class="chip-actions-label">{{ picked.ageGroup.name }}</span>
              <button
                type="button"
                class="squad-btn"
                :style="tableLinkStyle"
                data-testid="squad-table"
                @click="
                  goToTableWithFilters(
                    picked.ageGroup.id,
                    league.id,
                    division.id
                  )
                "
              >
                Table
              </button>
              <button
                type="button"
                class="squad-btn"
                :style="matchesLinkStyle"
                data-testid="squad-matches"
                @click="
                  goToMatchesWithFilters(
                    picked.ageGroup.id,
                    league.id,
                    division.id
                  )
                "
              >
                Matches
              </button>
            </div>
          </li>
        </template>
      </ul>
    </div>
  </div>
</template>

<script>
import { ref, reactive, computed, onMounted } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../../config/api';
import { hasAnyRole } from '../../utils/roles';
import LiveUpdatesTeaser from './LiveUpdatesTeaser.vue';
import TeamChannelsCard from '@/components/notifications/TeamChannelsCard.vue';
import NotificationsCard from '@/components/notifications/NotificationsCard.vue';
import { useTeamFollows } from '@/composables/useTeamFollows';
import {
  useNotificationSetup,
  openSetupGuide,
} from '@/composables/useNotificationSetup';

export default {
  name: 'FanProfile',
  components: { LiveUpdatesTeaser, TeamChannelsCard, NotificationsCard },
  emits: ['logout', 'navigate'],
  setup(props, { emit }) {
    const authStore = useAuthStore();
    const club = ref(null);
    const clubTeams = ref([]);
    const upcomingMatches = ref([]);
    const showEditProfile = ref(false);
    const saving = ref(false);

    // --- My squads (SB-1543, SB-1608) ---
    // null until loaded; stays null for non-fans so the card does not render.
    const teamOptions = ref(null);
    const showSquadPicker = ref(false);
    const squadSaving = ref(false);
    const squadSaveError = ref(null);
    const selectedSquads = ref(new Set());
    const {
      follows,
      ensureLoaded: ensureFollowsLoaded,
      refresh: refreshFollows,
      unfollow,
    } = useTeamFollows();
    const { currentStep: deviceStep } = useNotificationSetup();

    const editForm = reactive({
      display_name: '',
      email: '',
    });

    const displayName = computed(() => {
      return (
        authStore.state.profile?.display_name ||
        authStore.state.profile?.username ||
        'Fan'
      );
    });

    const pickOptions = computed(() => teamOptions.value?.options || []);

    const squadKey = (teamId, ageGroupId) => `${teamId}:${ageGroupId}`;

    const sameSlot = (a, b) =>
      a.league_name === b.league_name && a.age_group?.id === b.age_group?.id;

    // "IFA · Homegrown · U15"; the team name is added only when the club has
    // more than one squad at that league and age (the futsal case).
    const optionLabel = option => {
      const parts = [
        option.club_name || teamOptions.value?.club?.name,
        option.league_name,
        option.age_group?.name,
      ];
      if (pickOptions.value.filter(o => sameSlot(o, option)).length > 1) {
        parts.push(option.name);
      }
      return parts.filter(Boolean).join(' · ');
    };

    // Inside a league group the league is already the heading.
    const squadOptionLabel = option => {
      const crowded =
        pickOptions.value.filter(o => sameSlot(o, option)).length > 1;
      return crowded
        ? `${option.age_group?.name} · ${option.name}`
        : option.age_group?.name;
    };

    // The team a manager or admin assigned by invite; never the fan's choice.
    const currentOption = computed(() => {
      const opts = teamOptions.value;
      if (!opts?.current_team_id || !opts?.current_age_group_id) return null;
      return (
        pickOptions.value.find(
          o =>
            o.team_id === opts.current_team_id &&
            o.age_group?.id === opts.current_age_group_id
        ) || null
      );
    });

    // A follow from before squads existed (no age group) covers every age
    // group of its team, so it shows as all of that team's squads.
    const followedSquadKeys = computed(() => {
      const keys = new Set();
      for (const f of follows.value) {
        if (f.age_group_id != null) {
          keys.add(squadKey(f.team_id, f.age_group_id));
        } else {
          pickOptions.value
            .filter(o => o.team_id === f.team_id)
            .forEach(o => keys.add(squadKey(o.team_id, o.age_group.id)));
        }
      }
      return keys;
    });

    const clubTeamIds = computed(
      () => new Set(pickOptions.value.map(o => o.team_id))
    );

    // One chip per follow row: a whole-team follow is one "every age group"
    // chip, not one per squad (SB-1618).
    const chipFor = f => {
      const age = f.age_group_id ?? null;
      const key = `${f.team_id}-${age ?? 'all'}`;
      const option = pickOptions.value.find(
        o => o.team_id === f.team_id && (age == null || o.age_group?.id === age)
      );
      let label;
      if (option && age != null) {
        label = optionLabel(option);
      } else if (option) {
        label = [
          option.club_name || teamOptions.value?.club?.name,
          option.league_name,
          'every age group',
        ]
          .filter(Boolean)
          .join(' · ');
      } else {
        label = [
          f.team?.name || `Team #${f.team_id}`,
          f.team?.division?.leagues?.name,
          f.age_group?.name || 'every age group',
        ]
          .filter(Boolean)
          .join(' · ');
      }
      return { key, label, teamId: f.team_id, ageGroupId: age };
    };

    const clubAlerts = computed(() =>
      follows.value.filter(f => clubTeamIds.value.has(f.team_id)).map(chipFor)
    );

    const otherAlerts = computed(() =>
      follows.value.filter(f => !clubTeamIds.value.has(f.team_id)).map(chipFor)
    );

    const stopAlerts = async chip => {
      squadSaveError.value = null;
      const result = await unfollow(chip.teamId, chip.ageGroupId);
      if (result?.success === false) {
        squadSaveError.value = 'Could not stop those alerts';
      }
    };

    const squadGroups = computed(() => {
      const groups = new Map();
      pickOptions.value
        .filter(o => o.age_group)
        .forEach(o => {
          const league = o.league_name || 'Other';
          if (!groups.has(league)) groups.set(league, []);
          groups.get(league).push(o);
        });
      return [...groups].map(([league, options]) => ({ league, options }));
    });

    const upcomingMatchCount = computed(() => {
      return upcomingMatches.value.length;
    });

    const clubColors = computed(() => {
      return {
        primary: club.value?.primary_color || '#1e3a8a',
        secondary: club.value?.secondary_color || '#3b82f6',
      };
    });

    const heroCardStyle = computed(() => {
      return {
        background: `linear-gradient(135deg, ${clubColors.value.primary} 0%, ${clubColors.value.secondary} 100%)`,
      };
    });

    // Club-themed styles for the teams section
    const clubTeamsStyle = computed(() => {
      return {
        '--club-primary': clubColors.value.primary,
        '--club-secondary': clubColors.value.secondary,
      };
    });

    // SB-1675: one squad's Table / Matches open at a time, under its line.
    const picked = ref(null);
    const lineKey = (league, division) => `${league.id}-${division.id}`;
    const isPicked = (league, division, ageGroup) =>
      picked.value?.key === lineKey(league, division) &&
      picked.value.ageGroup.id === ageGroup.id;
    const pickSquad = (league, division, ageGroup) => {
      picked.value = isPicked(league, division, ageGroup)
        ? null
        : { key: lineKey(league, division), ageGroup };
    };

    const tableLinkStyle = computed(() => {
      return {
        background: `${clubColors.value.secondary}20`,
        color: clubColors.value.primary,
      };
    });

    const matchesLinkStyle = computed(() => {
      return {
        background: `${clubColors.value.primary}20`,
        color: clubColors.value.primary,
      };
    });

    // Group teams by League > Division > Age Groups
    const groupedTeams = computed(() => {
      const leagues = {};

      clubTeams.value.forEach(team => {
        const leagueId = team.leagues?.id || team.league_id;
        const leagueName =
          team.leagues?.name || team.league_name || 'Unknown League';

        if (!leagues[leagueId]) {
          leagues[leagueId] = {
            id: leagueId,
            name: leagueName,
            divisions: {},
          };
        }

        // Process team_mappings for division and age group info
        const mappings = team.team_mappings || [];
        mappings.forEach(mapping => {
          const divisionId = mapping.divisions?.id || mapping.division_id;
          const divisionName = mapping.divisions?.name || 'Unknown Division';
          const ageGroupId = mapping.age_groups?.id || mapping.age_group_id;
          const ageGroupName = mapping.age_groups?.name || 'Unknown';

          if (!divisionId) return;

          if (!leagues[leagueId].divisions[divisionId]) {
            leagues[leagueId].divisions[divisionId] = {
              id: divisionId,
              name: divisionName,
              ageGroups: {},
            };
          }

          if (
            ageGroupId &&
            !leagues[leagueId].divisions[divisionId].ageGroups[ageGroupId]
          ) {
            leagues[leagueId].divisions[divisionId].ageGroups[ageGroupId] = {
              id: ageGroupId,
              name: ageGroupName,
              leagueId: leagueId,
              divisionId: divisionId,
            };
          }
        });
      });

      // Convert to sorted array
      return Object.values(leagues)
        .map(league => ({
          ...league,
          divisions: Object.values(league.divisions)
            .map(division => ({
              ...division,
              ageGroups: Object.values(division.ageGroups).sort((a, b) =>
                a.name.localeCompare(b.name, undefined, { numeric: true })
              ),
            }))
            .sort((a, b) => a.name.localeCompare(b.name)),
        }))
        .sort((a, b) => a.name.localeCompare(b.name));
    });

    const formatDate = dateString => {
      if (!dateString) return '';
      return new Date(dateString).toLocaleDateString('en-US', {
        month: 'short',
        year: 'numeric',
      });
    };

    const formatMatchDate = dateString => {
      if (!dateString) return '';
      return new Date(dateString).toLocaleDateString('en-US', {
        weekday: 'short',
        month: 'short',
        day: 'numeric',
      });
    };

    const fetchClub = async () => {
      const clubId = authStore.state.profile?.club_id;
      if (!clubId) return;

      try {
        const response = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/clubs/${clubId}`
        );
        if (response) {
          club.value = response;
          // Fetch club teams after getting club
          await fetchClubTeams(clubId);
        }
      } catch (error) {
        console.error('Error fetching club:', error);
      }
    };

    const fetchClubTeams = async clubId => {
      try {
        const response = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/clubs/${clubId}/teams`
        );
        if (response) {
          clubTeams.value = response;
        }
      } catch (error) {
        console.error('Error fetching club teams:', error);
      }
    };

    const fetchUpcomingMatches = async () => {
      try {
        const response = await fetch(`${getApiBaseUrl()}/api/matches/upcoming`);
        if (response.ok) {
          const matches = await response.json();
          // Filter to club teams if user is a club fan
          if (club.value && clubTeams.value.length > 0) {
            const teamIds = clubTeams.value.map(t => t.id);
            upcomingMatches.value = matches.filter(
              m =>
                teamIds.includes(m.home_team_id) ||
                teamIds.includes(m.away_team_id)
            );
          } else {
            upcomingMatches.value = matches.slice(0, 10);
          }
        }
      } catch (error) {
        console.error('Error fetching upcoming matches:', error);
      }
    };

    const fetchTeamOptions = async () => {
      if (
        !hasAnyRole(['team-fan', 'club-fan'], authStore.state.profile?.role)
      ) {
        return;
      }
      try {
        teamOptions.value = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/me/team-options`
        );
      } catch (error) {
        // A 403 means this account does not pick a team; leave the card out.
        console.error('Error fetching team options:', error);
        teamOptions.value = null;
      }
    };

    const openSquadPicker = () => {
      selectedSquads.value = new Set(followedSquadKeys.value);
      squadSaveError.value = null;
      showSquadPicker.value = true;
    };

    const closeSquadPicker = () => {
      showSquadPicker.value = false;
      squadSaveError.value = null;
    };

    const toggleSquad = option => {
      const key = squadKey(option.team_id, option.age_group.id);
      const next = new Set(selectedSquads.value);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      selectedSquads.value = next;
    };

    const saveSquads = async () => {
      if (squadSaving.value) return;
      squadSaving.value = true;
      squadSaveError.value = null;
      const squads = pickOptions.value
        .filter(o =>
          selectedSquads.value.has(squadKey(o.team_id, o.age_group?.id))
        )
        .map(o => ({ team_id: o.team_id, age_group_id: o.age_group.id }));
      try {
        await authStore.apiRequest(`${getApiBaseUrl()}/api/me/squad-follows`, {
          method: 'PUT',
          body: JSON.stringify({ squads }),
        });
        await refreshFollows();
        showSquadPicker.value = false;
      } catch (error) {
        // The API's detail ("Pick only squads in your club") is the sentence
        // the fan needs.
        squadSaveError.value = error.message || 'Could not save your squads';
      } finally {
        squadSaving.value = false;
      }
    };

    const initEditForm = () => {
      editForm.display_name = authStore.state.profile?.display_name || '';
      editForm.email = authStore.state.profile?.email || '';
    };

    const openEditProfile = () => {
      initEditForm();
      showEditProfile.value = true;
    };

    const saveProfile = async () => {
      saving.value = true;
      try {
        const result = await authStore.updateProfile({
          display_name: editForm.display_name,
          email: editForm.email,
        });
        if (result.success) {
          showEditProfile.value = false;
        }
      } catch (error) {
        console.error('Error saving profile:', error);
      } finally {
        saving.value = false;
      }
    };

    const goToTeam = team => {
      // Extract filter IDs from team data
      // The team object from get_club_teams includes:
      // - age_groups: array of {id, name} (processed by backend)
      // - team_mappings: raw data with nested age_groups and divisions
      // - leagues: {id, name} from foreign key
      // - league_id: direct column value

      // Get age group ID - try processed array first, then raw team_mappings
      const ageGroupId =
        team.age_groups?.[0]?.id ||
        team.team_mappings?.[0]?.age_groups?.id ||
        null;

      // Get league ID - try leagues object first, then direct column
      const leagueId = team.leagues?.id || team.league_id || null;

      // Get division ID from team_mappings
      const divisionId = team.team_mappings?.[0]?.divisions?.id || null;

      const filters = {
        ageGroupId,
        leagueId,
        divisionId,
      };

      console.log('Navigating to table with filters:', filters);
      console.log('Team data:', {
        age_groups: team.age_groups,
        team_mappings: team.team_mappings,
        leagues: team.leagues,
        league_id: team.league_id,
      });

      // Navigate to table with filters
      emit('navigate', 'table', filters);
    };

    const goToTableWithFilters = (ageGroupId, leagueId, divisionId) => {
      const filters = { ageGroupId, leagueId, divisionId };
      emit('navigate', 'table', filters);
    };

    const goToMatchesWithFilters = (ageGroupId, leagueId, divisionId) => {
      const filters = { ageGroupId, leagueId, divisionId };
      emit('navigate', 'scores', filters);
    };

    onMounted(async () => {
      fetchTeamOptions();
      ensureFollowsLoaded();
      await fetchClub();
      await fetchUpcomingMatches();
    });

    return {
      authStore,
      club,
      clubTeams,
      groupedTeams,
      upcomingMatches,
      showEditProfile,
      saving,
      editForm,
      displayName,
      follows,
      teamOptions,
      showSquadPicker,
      squadSaving,
      squadSaveError,
      selectedSquads,
      currentOption,
      clubAlerts,
      otherAlerts,
      stopAlerts,
      deviceStep,
      openSetupGuide,
      squadGroups,
      squadKey,
      optionLabel,
      squadOptionLabel,
      openSquadPicker,
      closeSquadPicker,
      toggleSquad,
      saveSquads,
      upcomingMatchCount,
      heroCardStyle,
      clubTeamsStyle,
      picked,
      lineKey,
      isPicked,
      pickSquad,
      tableLinkStyle,
      matchesLinkStyle,
      formatDate,
      formatMatchDate,
      openEditProfile,
      saveProfile,
      goToTeam,
      goToTableWithFilters,
      goToMatchesWithFilters,
    };
  },
};
</script>

<style scoped>
.fan-dashboard {
  max-width: 900px;
  margin: 0 auto;
  padding: 20px;
}

/* Hero Card */
.hero-card {
  display: flex;
  gap: 30px;
  padding: 30px;
  border-radius: 16px;
  color: white;
  margin-bottom: 30px;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.2);
}

.hero-logo {
  flex-shrink: 0;
}

.club-logo-img {
  width: 120px;
  height: 120px;
  object-fit: contain;
  border-radius: 12px;
}

.club-logo-placeholder,
.league-logo-placeholder {
  width: 120px;
  height: 120px;
  background: rgba(255, 255, 255, 0.2);
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.club-logo-placeholder span {
  font-size: 48px;
  font-weight: bold;
  color: white;
}

.league-logo-placeholder span {
  font-size: 48px;
}

.hero-info {
  flex: 1;
}

.club-name-row {
  display: flex;
  align-items: center;
  gap: 15px;
  margin-bottom: 8px;
}

.club-name {
  font-size: 28px;
  font-weight: 700;
  margin: 0;
}

.role-badge {
  background: rgba(255, 255, 255, 0.2);
  padding: 4px 12px;
  border-radius: 20px;
  font-size: 12px;
  font-weight: 600;
  text-transform: uppercase;
}

.location-line {
  font-size: 14px;
  opacity: 0.9;
  margin-bottom: 10px;
}

.fan-info {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 20px;
  font-size: 14px;
  opacity: 0.9;
}

.separator {
  opacity: 0.5;
}

.hero-stats {
  display: flex;
  gap: 30px;
  margin-bottom: 20px;
}

.hero-stat {
  text-align: center;
}

.stat-number {
  display: block;
  font-size: 28px;
  font-weight: 700;
}

.stat-label {
  display: block;
  font-size: 12px;
  opacity: 0.8;
  text-transform: uppercase;
}

.hero-actions {
  display: flex;
  gap: 12px;
}

.action-btn {
  padding: 10px 20px;
  border-radius: 8px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  border: none;
  font-size: 14px;
}

.action-btn.primary {
  background: white;
  color: #1e3a8a;
}

.action-btn.primary:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
}

.action-btn.secondary {
  background: rgba(255, 255, 255, 0.2);
  color: white;
  border: 1px solid rgba(255, 255, 255, 0.3);
}

.action-btn.secondary:hover {
  background: rgba(255, 255, 255, 0.3);
}

/* My Team (SB-1543) */
.my-team-section {
  background: rgb(var(--color-card));
  border-radius: 12px;
  padding: 25px;
  margin-bottom: 25px;
  border: 1px solid rgb(var(--color-line));
  color: rgb(var(--color-fg));
}

.my-team-section h3 {
  margin-bottom: 12px;
  font-size: 18px;
}

.assigned-team {
  font-size: 14px;
  margin-bottom: 12px;
}

.assigned-note {
  display: block;
  font-size: 12px;
  color: rgb(var(--color-fg-muted));
}

.squad-chips {
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.alerts-group {
  font-size: 13px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: rgb(var(--color-fg-muted));
  margin: 16px 0 8px;
}

.device-line {
  font-size: 13px;
  color: rgb(var(--color-fg));
  background: rgb(var(--color-surface-alt));
  border: 1px solid rgb(var(--color-line));
  border-radius: 8px;
  padding: 8px 12px;
  margin-bottom: 12px;
}

.device-line .link-btn {
  background: none;
  border: none;
  padding: 0 0 0 4px;
  font: inherit;
  font-weight: 600;
  color: #3b82f6;
  text-decoration: underline;
  cursor: pointer;
}

.chip-remove {
  background: none;
  border: none;
  padding: 0 0 0 6px;
  font-size: 15px;
  line-height: 1;
  color: rgb(var(--color-fg-muted));
  cursor: pointer;
}

.chip-remove:hover {
  color: rgb(var(--color-fg));
}

.squad-chip {
  display: inline-flex;
  align-items: center;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 13px;
  background: rgb(var(--color-surface-alt));
  border: 1px solid rgb(var(--color-line));
}

.squad-group {
  border: 1px solid rgb(var(--color-line));
  border-radius: 8px;
  padding: 8px 12px 10px;
  margin: 0 0 12px;
}

.squad-group legend {
  font-size: 13px;
  font-weight: 600;
  padding: 0 4px;
  color: rgb(var(--color-fg));
}

.squad-option {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  font-size: 14px;
  color: rgb(var(--color-fg));
  cursor: pointer;
}

.my-team-hint {
  color: rgb(var(--color-fg-muted));
  font-size: 14px;
  margin-bottom: 12px;
}

.action-btn.my-team-pick-btn {
  background: #3b82f6;
  color: white;
}

.team-error {
  margin-top: 10px;
  color: #dc2626;
  font-size: 14px;
}

/* Club Teams Section - Grouped Layout */
.club-teams-section {
  background: rgb(var(--color-card));
  border-radius: 12px;
  padding: 25px;
  margin-bottom: 25px;
  border: 1px solid rgb(var(--color-line));
}

.club-teams-section h3 {
  color: rgb(var(--color-fg));
  margin-bottom: 12px;
  font-size: 18px;
}

.team-lines {
  list-style: none;
  margin: 0;
  padding: 0;
  border: 1px solid rgb(var(--color-line));
  border-radius: 10px;
  overflow: hidden;
}

.team-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
  padding: 8px 12px;
  border-bottom: 1px solid rgb(var(--color-line));
}

.team-line:last-child {
  border-bottom: none;
}

.line-label {
  flex: 0 0 210px;
  font-size: 13px;
  color: rgb(var(--color-fg-muted));
}

.line-label strong {
  color: rgb(var(--color-fg));
  font-weight: 600;
}

.age-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  flex: 1;
}

.age-chip {
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 500;
  border: 1px solid rgb(var(--color-line));
  background: transparent;
  color: rgb(var(--color-fg));
  cursor: pointer;
}

.age-chip:hover {
  border-color: var(--club-primary);
}

.age-chip.active {
  background: var(--club-primary);
  border-color: var(--club-primary);
  color: #fff;
}

.chip-actions {
  flex-basis: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
}

.chip-actions-label {
  font-size: 13px;
  font-weight: 600;
  color: rgb(var(--color-fg));
}

.link-btn {
  padding: 6px 14px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  border: none;
}

.squad-btn {
  padding: 4px 12px;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  border: none;
}

.squad-btn:hover {
  filter: brightness(0.9);
}

@media (max-width: 640px) {
  .line-label {
    flex-basis: 100%;
  }
}

.upcoming-section {
  background: rgb(var(--color-card));
  border-radius: 12px;
  padding: 25px;
  margin-bottom: 25px;
  border: 1px solid rgb(var(--color-line));
}

.upcoming-section h3 {
  color: rgb(var(--color-fg));
  margin-bottom: 20px;
  font-size: 18px;
}

.matches-list {
  display: grid;
  gap: 10px;
}

.match-card {
  display: grid;
  grid-template-columns: 100px 1fr 80px;
  align-items: center;
  padding: 15px;
  background: rgb(var(--color-surface-alt));
  border-radius: 8px;
  border: 1px solid rgb(var(--color-line));
}

.match-date {
  font-size: 12px;
  color: rgb(var(--color-fg-muted));
  font-weight: 500;
}

.match-teams {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
}

.home-team,
.away-team {
  font-weight: 500;
  color: rgb(var(--color-fg));
}

.vs {
  color: rgb(var(--color-fg-muted));
  font-size: 12px;
}

.match-type {
  text-align: right;
  font-size: 11px;
  color: rgb(var(--color-fg-muted));
  text-transform: uppercase;
}

/* Features Section */
/* Modal */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-overlay);
}

.edit-modal {
  background: rgb(var(--color-card));
  border-radius: 12px;
  width: 90%;
  max-width: 450px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px;
  border-bottom: 1px solid rgb(var(--color-line));
}

.modal-header h3 {
  margin: 0;
  color: rgb(var(--color-fg));
}

.close-btn {
  background: none;
  border: none;
  font-size: 24px;
  color: rgb(var(--color-fg-muted));
  cursor: pointer;
}

.close-btn:hover {
  color: rgb(var(--color-fg));
}

.modal-body {
  padding: 20px;
}

.form-group {
  margin-bottom: 20px;
}

.form-group label {
  display: block;
  margin-bottom: 8px;
  font-weight: 600;
  color: rgb(var(--color-fg));
}

.form-group input,
.form-group select {
  width: 100%;
  padding: 12px;
  border: 1px solid rgb(var(--color-line));
  border-radius: 8px;
  font-size: 14px;
  box-sizing: border-box;
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
}

.form-group input:focus,
.form-group select:focus {
  outline: none;
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1);
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding: 20px;
  border-top: 1px solid rgb(var(--color-line));
}

.cancel-btn {
  padding: 10px 20px;
  background: rgb(var(--color-surface-alt));
  border: 1px solid rgb(var(--color-line));
  border-radius: 8px;
  color: rgb(var(--color-fg-muted));
  cursor: pointer;
  font-weight: 500;
}

.cancel-btn:hover {
  background: rgb(var(--color-line));
}

.save-btn {
  padding: 10px 20px;
  background: #3b82f6;
  border: none;
  border-radius: 8px;
  color: white;
  cursor: pointer;
  font-weight: 500;
}

.save-btn:hover:not(:disabled) {
  background: #2563eb;
}

.save-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

/* Responsive */
@media (max-width: 768px) {
  .hero-card {
    flex-direction: column;
    text-align: center;
    padding: 25px;
  }

  .hero-logo {
    margin: 0 auto 20px;
  }

  .club-name-row {
    flex-direction: column;
    gap: 10px;
  }

  .fan-info {
    flex-direction: column;
    gap: 5px;
  }

  .separator {
    display: none;
  }

  .hero-stats {
    justify-content: center;
  }

  .hero-actions {
    flex-direction: column;
  }

  .match-card {
    grid-template-columns: 1fr;
    gap: 8px;
    text-align: center;
  }

  .match-type {
    text-align: center;
  }
}

/* Phone first (SB-1675): fans are on their phones */
@media (max-width: 640px) {
  .fan-dashboard {
    padding: 0;
  }

  .hero-card {
    display: grid;
    grid-template-columns: 56px 1fr;
    gap: 4px 12px;
    padding: 16px;
    margin-bottom: 12px;
    text-align: left;
    border-radius: 12px;
  }

  .hero-logo {
    margin: 0;
  }

  .club-logo-img,
  .club-logo-placeholder,
  .league-logo-placeholder {
    width: 56px;
    height: 56px;
  }

  .club-logo-placeholder span,
  .league-logo-placeholder span {
    font-size: 24px;
  }

  .club-name-row {
    flex-direction: row;
    flex-wrap: wrap;
    gap: 6px 8px;
    margin-bottom: 2px;
  }

  .club-name {
    font-size: 20px;
  }

  .role-badge {
    font-size: 10px;
    padding: 2px 8px;
  }

  .location-line {
    font-size: 12px;
    margin-bottom: 2px;
  }

  .fan-info {
    flex-direction: row;
    flex-wrap: wrap;
    gap: 0 6px;
    font-size: 12px;
    margin-bottom: 10px;
  }

  .separator {
    display: inline;
  }

  .hero-stats {
    justify-content: flex-start;
    gap: 20px;
    margin-bottom: 10px;
  }

  .stat-number {
    font-size: 18px;
  }

  .stat-label {
    font-size: 10px;
  }

  .hero-actions {
    flex-direction: row;
  }

  .action-btn {
    padding: 8px 14px;
    font-size: 13px;
  }

  .my-team-section,
  .upcoming-section,
  .club-teams-section {
    padding: 16px;
    margin-bottom: 12px;
  }

  .upcoming-section,
  .club-teams-section {
    margin-top: 12px;
  }
}
</style>
