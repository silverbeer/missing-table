<template>
  <div class="my-club">
    <!-- SB-792: an admin belongs to no club, so they choose a team; asking
         beats guessing. It stays, to switch clubs without leaving. -->
    <div v-if="isAdmin" class="admin-team-picker">
      <label for="admin-team-select">Viewing team</label>
      <select
        id="admin-team-select"
        :value="team?.id ?? ''"
        data-testid="admin-team-select"
        @change="pickAnyTeam(Number($event.target.value))"
      >
        <option value="" disabled>Choose a team…</option>
        <option v-for="t in allTeams" :key="t.id" :value="t.id">
          {{ adminLabel(t) }}
        </option>
      </select>
    </div>

    <div
      v-if="needsTeamChoice"
      class="my-club-state"
      data-testid="admin-choose-team"
    >
      <h3>Choose a team</h3>
      <p>
        You are signed in as an admin, so you are not tied to a club. Pick any
        team above to see its squad and Golden Boot board.
      </p>
    </div>
    <div v-else-if="error" class="my-club-state" role="alert">
      <p>{{ error }}</p>
      <button
        v-if="canRetry"
        type="button"
        class="my-club-retry"
        @click="loadClub"
      >
        Try again
      </button>
    </div>
    <div v-else-if="!data" class="my-club-state" role="status">
      <p>Loading your club...</p>
    </div>
    <div v-else-if="!team" class="my-club-state">
      <p>This club has no teams yet.</p>
    </div>

    <template v-else>
      <TeamPicker
        :teams="data.teams"
        :team="team"
        :age-group="ageGroup"
        :own-team-ids="ownTeams.map(t => t.team_id)"
        @pick="pick"
      />
      <ClubHeader
        :club="data.club"
        :team="team"
        :age-group="ageGroup"
        :kit="kit"
        :matches="matches"
        :failed="matchesFailed"
        @open-match="$emit('open-match', $event)"
      />

      <nav class="my-club-tabs" aria-label="My Club">
        <button
          v-for="t in TABS"
          :key="t.view"
          type="button"
          :class="{ active: view === t.view }"
          :style="view === t.view ? { borderColor: kit.trim } : null"
          :aria-current="view === t.view ? 'page' : undefined"
          :data-testid="`tab-${t.view}`"
          @click="go({ view: t.view })"
        >
          {{ t.label }}
        </button>
      </nav>

      <GoldenBoot
        v-if="view === 'golden-boot'"
        :key="team.id"
        :team-id="team.id"
        :age-group-id="ageGroup?.id ?? null"
        :homegrown="team.homegrown"
        :own-player-id="ownPlayerId"
        :kit="kit"
      />
      <SquadTab
        v-else
        :squad="squad"
        :failed="squadFailed"
        :kit="kit"
        :viewer-id="viewerId"
        @retry="loadTeam"
        @view-player="$emit('viewPlayer', $event)"
      />

      <TeamChannelsCard
        :team-id="team.id"
        :age-group-id="ageGroup?.id ?? null"
      />
    </template>
  </div>
</template>

<script setup>
/**
 * My Club (SB-2222): one club's teams, by league and age group, each with its
 * squad and Golden Boot. The address holds what is shown (`view`, `teamId`,
 * `ageGroupId`); this page reads them as props and asks for a change with
 * `navigate`.
 */
import { computed, onMounted, ref, watch } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { hasAnyRole } from '@/utils/roles';
import { brandedKit, defaultKit, kitFromCrest } from '@/utils/clubKit';
import { chooseTeam } from '@/utils/myClub';
import ClubHeader from '@/components/myclub/ClubHeader.vue';
import SquadTab from '@/components/myclub/SquadTab.vue';
import TeamPicker from '@/components/myclub/TeamPicker.vue';
import TeamChannelsCard from '@/components/notifications/TeamChannelsCard.vue';
import GoldenBoot from './GoldenBoot.vue';

defineOptions({ name: 'TeamRosterPage' });

const TABS = [
  { view: 'squad', label: 'Squad' },
  { view: 'golden-boot', label: 'Golden Boot' },
];

const props = defineProps({
  view: { type: String, default: 'squad' },
  teamId: { type: Number, default: null },
  ageGroupId: { type: Number, default: null },
});
const emit = defineEmits(['viewPlayer', 'navigate', 'open-match']);

const authStore = useAuthStore();
const profile = computed(() => authStore.state.profile || {});
const isAdmin = computed(() => hasAnyRole(['admin'], profile.value.role));
const viewerId = computed(() => profile.value.id || null);

const get = path =>
  authStore.apiRequest(`${getApiBaseUrl()}${path}`, { method: 'GET' });

// --- The club ---------------------------------------------------------------

const data = ref(null);
const error = ref(null);
const canRetry = ref(false);
const allTeams = ref([]);
// The viewer's current teams as a player, newest first.
const memberships = ref([]);

const ownTeams = computed(() =>
  memberships.value.length
    ? memberships.value
    : profile.value.team_id
      ? [{ team_id: profile.value.team_id, age_group_id: null }]
      : []
);

const adminLabel = t =>
  [t.club?.name !== t.name && t.club?.name, t.name].filter(Boolean).join(' — ');

const clubId = computed(() => {
  if (isAdmin.value && props.teamId) {
    const asked = allTeams.value.find(t => t.id === props.teamId);
    if (asked) return asked.club?.id ?? asked.club_id ?? null;
  }
  return (
    memberships.value[0]?.team?.club?.id ||
    profile.value.club_id ||
    profile.value.team?.club_id ||
    null
  );
});

const ready = ref(false);
const needsTeamChoice = computed(
  () => ready.value && isAdmin.value && !clubId.value && !props.teamId
);

let clubRequest = 0;
const loadClub = async () => {
  const request = ++clubRequest;
  error.value = null;
  data.value = null;
  if (needsTeamChoice.value) return;
  if (!clubId.value) {
    canRetry.value = false;
    error.value = isAdmin.value
      ? 'This team is not linked to a club yet.'
      : 'You are not assigned to a team or club';
    return;
  }
  try {
    const loaded = await get(`/api/clubs/${clubId.value}/my-club`);
    if (request === clubRequest) data.value = loaded;
  } catch (err) {
    if (request !== clubRequest) return;
    console.error('Error loading My Club:', err);
    canRetry.value = true;
    error.value = "Your club couldn't load.";
  }
};

onMounted(async () => {
  const [teams, current] = await Promise.all([
    isAdmin.value
      ? get('/api/teams').catch(err => {
          console.error('Error loading teams for the admin picker:', err);
          return [];
        })
      : [],
    get('/api/auth/profile/teams/current').catch(err => {
      console.error('Error loading your teams:', err);
      return null;
    }),
  ]);
  allTeams.value = [...(Array.isArray(teams) ? teams : [])].sort((a, b) =>
    adminLabel(a).localeCompare(adminLabel(b))
  );
  memberships.value = current?.teams || [];
  ready.value = true;
  await loadClub();
});

watch(clubId, () => {
  if (ready.value) loadClub();
});

// --- The team and age group shown --------------------------------------------

const chosen = computed(() =>
  chooseTeam(
    data.value?.teams,
    { teamId: props.teamId, ageGroupId: props.ageGroupId },
    ownTeams.value
  )
);
const team = computed(() => chosen.value.team);
const ageGroup = computed(() => chosen.value.ageGroup);

const go = change =>
  emit('navigate', {
    view: props.view,
    teamId: team.value?.id ?? null,
    ageGroupId: ageGroup.value?.id ?? null,
    ...change,
  });
// The age group stays when the new team has it (chooseTeam falls back).
const pick = choice => go(choice);
const pickAnyTeam = teamId => go({ teamId, ageGroupId: null });

// undefined = loading, null = nobody has added one
const squad = ref(undefined);
const squadFailed = ref(false);
const matches = ref(null);
const matchesFailed = ref(false);

let teamRequest = 0;
const loadTeam = async () => {
  const request = ++teamRequest;
  squad.value = undefined;
  squadFailed.value = false;
  matches.value = null;
  matchesFailed.value = false;
  if (!team.value) return;

  const id = team.value.id;
  const age = ageGroup.value ? `age_group_id=${ageGroup.value.id}` : '';
  const season = data.value.season ? `season_id=${data.value.season.id}` : '';
  const current = () => request === teamRequest;

  // Apart, so one failing never blanks the other.
  await Promise.all([
    get(`/api/teams/${id}/squad?${age}`)
      .then(r => {
        if (current()) squad.value = r.squad;
      })
      .catch(err => {
        console.error('Error loading the squad:', err);
        if (current()) squadFailed.value = true;
      }),
    get(`/api/matches/team/${id}?${[season, age].filter(Boolean).join('&')}`)
      .then(r => {
        if (current()) matches.value = Array.isArray(r) ? r : [];
      })
      .catch(err => {
        console.error('Error loading fixtures for My Club:', err);
        if (current()) matchesFailed.value = true;
      }),
  ]);
};
watch(
  () => [team.value?.id, ageGroup.value?.id, data.value?.season?.id],
  loadTeam
);

const ownPlayerId = computed(
  () =>
    (viewerId.value &&
      squad.value?.find(p => p.user_id === viewerId.value)?.player_id) ||
    null
);

// --- Colours ----------------------------------------------------------------

const kit = ref(defaultKit());
watch(
  () => data.value?.club,
  async club => {
    if (!club) return;
    kit.value = brandedKit(club) || defaultKit();
    if (brandedKit(club)) return;
    const fromCrest = await kitFromCrest(club.logo_url);
    if (fromCrest && data.value?.club === club) kit.value = fromCrest;
  }
);
</script>

<style scoped>
.my-club {
  display: flex;
  flex-direction: column;
  gap: 20px;
  max-width: 1120px;
  margin: 0 auto;
}

.admin-team-picker {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
}

.admin-team-picker label {
  font-size: 14px;
  font-weight: 600;
  color: rgb(var(--color-fg-muted));
}

.admin-team-picker select {
  flex: 0 1 420px;
  min-width: 0;
  min-height: 44px;
  padding: 0 12px;
  border: 1px solid rgb(var(--color-line));
  border-radius: 10px;
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
  font-size: 15px;
}

.my-club-state {
  padding: 48px 24px;
  border-radius: 16px;
  background: rgb(var(--color-surface-alt));
  color: rgb(var(--color-fg-muted));
  text-align: center;
}

.my-club-state h3 {
  margin: 0 0 8px;
  font-size: 18px;
  font-weight: 700;
  color: rgb(var(--color-fg));
}

.my-club-state p {
  max-width: 420px;
  margin: 0 auto;
  font-size: 15px;
  line-height: 1.5;
}

.my-club-retry {
  min-height: 44px;
  margin-top: 12px;
  padding: 0 18px;
  border: 1px solid rgb(var(--color-line));
  border-radius: 999px;
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
  font-weight: 700;
  cursor: pointer;
}

.my-club-tabs {
  display: flex;
  gap: 4px;
  border-bottom: 2px solid rgb(var(--color-line));
}

.my-club-tabs button {
  min-height: 48px;
  margin-bottom: -2px;
  padding: 0 18px;
  border: 0;
  border-bottom: 4px solid transparent;
  background: none;
  color: rgb(var(--color-fg-muted));
  font-size: 17px;
  font-weight: 800;
  cursor: pointer;
}

.my-club-tabs button.active {
  color: rgb(var(--color-fg));
}
</style>
