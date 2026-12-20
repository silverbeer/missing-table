<template>
  <AdminPage
    title="Players Management"
    testid="admin-players"
    :loading="loading"
    :error="error"
    :empty="!players.length"
    empty-title="No players found"
    @retry="load"
  >
    <template #actions>
      <AppButton
        variant="primary"
        data-testid="admin-add-player-button"
        @click="adding = true"
        >+ Add Player</AppButton
      >
    </template>
    <template #top>
      <div
        class="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-[1.6fr_1fr_1fr_1fr]"
      >
        <AppInput
          v-model="search"
          type="search"
          placeholder="Search by name or email..."
          aria-label="Search by name or email"
        />
        <ClubCombobox
          v-model="clubId"
          :clubs="clubs"
          label="Filter by club"
          clear-label="All clubs"
          data-testid="players-club-filter"
        />
        <TeamCombobox
          v-model="teamId"
          :teams="clubTeams"
          label="Filter by team"
          clear-label="All teams"
          data-testid="players-team-filter"
        />
        <AppSelect
          v-model="source"
          aria-label="Accounts"
          data-testid="source-filter"
        >
          <option value="all">All Players</option>
          <option value="account">With Account</option>
          <option value="roster">Squad Only</option>
        </AppSelect>
      </div>
    </template>

    <!-- This filter only looks at the page on screen, so Next stays in reach. -->
    <EmptyState v-if="!visible.length" title="No players found"
      >None on this page.</EmptyState
    >
    <AdminTable v-else :columns="COLUMNS">
      <tr
        v-for="player in visible"
        class="[&>td]:align-middle"
        :key="`${player.source}-${player.id}`"
      >
        <td>
          <div class="flex items-center gap-3">
            <img
              v-if="player.photo_1_url"
              :src="player.photo_1_url"
              alt=""
              class="h-10 w-10 shrink-0 rounded-full object-cover"
            />
            <span
              v-else
              aria-hidden="true"
              class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-surface-alt text-fg-muted"
              >{{ initials(player.display_name) }}</span
            >
            <span class="font-semibold">
              {{ player.display_name || 'Unknown' }}
              <StatusBadge v-if="player.source === 'roster'"
                >No account</StatusBadge
              >
            </span>
          </div>
        </td>
        <td class="text-fg-muted">{{ player.email || '—' }}</td>
        <td class="text-fg-muted">{{ player.player_number ?? '—' }}</td>
        <td>
          <div class="flex flex-wrap gap-1">
            <StatusBadge
              v-for="assignment in player.current_teams || []"
              :key="assignment.id"
              tone="info"
              >{{ assignment.team?.name || 'Unknown Team' }}</StatusBadge
            >
            <em v-if="!player.current_teams?.length" class="text-fg-muted"
              >No team assigned</em
            >
          </div>
        </td>
        <td>
          <em v-if="player.source === 'roster'" class="text-xs text-fg-muted"
            >Managed via team squad</em
          >
          <div v-else class="-my-3 -mr-2 flex justify-end whitespace-nowrap">
            <AppButton variant="quiet" @click="editing = player"
              >Edit</AppButton
            >
            <AppButton variant="quiet" @click="teamsOf = player"
              >Teams</AppButton
            >
          </div>
        </td>
      </tr>
    </AdminTable>

    <nav
      aria-label="Pagination"
      class="mt-4 flex items-center justify-between gap-3"
    >
      <p class="text-sm text-fg-muted">
        Showing {{ offset + 1 }} to {{ Math.min(offset + PAGE, total) }} of
        {{ total }} results
      </p>
      <div class="flex gap-2">
        <AppButton :disabled="offset === 0" @click="page(-1)"
          >Previous</AppButton
        >
        <AppButton :disabled="offset + PAGE >= total" @click="page(1)"
          >Next</AppButton
        >
      </div>
    </nav>
  </AdminPage>

  <!-- Outside the page: it swaps its list for "Loading…" while these reload. -->
  <NewPlayerDialog
    v-if="adding"
    :teams="teams"
    :team-id="teamId"
    :seasons="seasons || []"
    :age-groups="ageGroups || []"
    @saved="saved"
    @close="adding = false"
  />
  <EditPlayerDialog
    v-if="editing"
    :player="editing"
    @saved="saved"
    @close="editing = null"
  />
  <PlayerTeamsDialog
    v-if="teamsOf"
    :player="teamsOf"
    :teams="teams"
    :seasons="seasons || []"
    :age-groups="ageGroups || []"
    :reload="reloadTeamsPlayer"
    @close="teamsOf = null"
  />
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import ClubCombobox from '@/components/ui/ClubCombobox.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import TeamCombobox from '@/components/ui/TeamCombobox.vue';
import { useReferenceList } from '@/composables/useReferenceList';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { initials } from '@/utils/initials';
import AdminPage from './AdminPage.vue';
import AdminTable from './AdminTable.vue';
import EditPlayerDialog from './players/EditPlayerDialog.vue';
import NewPlayerDialog from './players/NewPlayerDialog.vue';
import PlayerTeamsDialog from './players/PlayerTeamsDialog.vue';

const PAGE = 50;
const TYPING_MS = 300;
const COLUMNS = [
  'Player',
  'Email',
  'Shirt #',
  'Current Teams',
  { label: 'Actions', hidden: true },
];

const authStore = useAuthStore();
const players = ref([]);
const total = ref(0);
const offset = ref(0);
const loading = ref(true);
const error = ref(null);

const search = ref('');
const clubId = ref(null);
const teamId = ref(null);
const source = ref('all'); // all | account | roster
const visible = computed(() =>
  players.value.filter(p => source.value === 'all' || p.source === source.value)
);

const byName = (a, b) => (a.name || '').localeCompare(b.name || '');
const { list: allClubs, load: loadClubs } = useReferenceList(
  'clubs?include_empty=true'
);
const { list: allTeams, load: loadTeams } = useReferenceList('teams');
const { list: seasons, load: loadSeasons } = useReferenceList('seasons');
const { list: ageGroups, load: loadAgeGroups } = useReferenceList('age-groups');
const clubs = computed(() => [...(allClubs.value || [])].sort(byName));
const teams = computed(() => [...(allTeams.value || [])].sort(byName));
const clubTeams = computed(() =>
  teams.value.filter(t => !clubId.value || t.club_id === clubId.value)
);

// An answer to an older question must not land last.
let asked = 0;
const load = async () => {
  const mine = ++asked;
  loading.value = true;
  error.value = null;
  const params = new URLSearchParams({ limit: PAGE, offset: offset.value });
  if (search.value) params.set('search', search.value);
  if (clubId.value) params.set('club_id', clubId.value);
  if (teamId.value) params.set('team_id', teamId.value);
  try {
    const answer = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/admin/players?${params}`
    );
    if (mine !== asked) return;
    players.value = answer.players || [];
    total.value = answer.total || 0;
  } catch (err) {
    if (mine === asked) error.value = err.message;
  } finally {
    if (mine === asked) loading.value = false;
  }
};

const fromTheTop = () => {
  offset.value = 0;
  return load();
};
const page = step => {
  offset.value = Math.max(0, offset.value + step * PAGE);
  return load();
};

let typing = null;
watch(search, () => {
  clearTimeout(typing);
  typing = setTimeout(fromTheTop, TYPING_MS);
});
onBeforeUnmount(() => clearTimeout(typing));
watch(clubId, () => {
  // A team from another club would filter the list to nobody, unseen.
  if (!clubTeams.value.some(t => t.id === teamId.value)) teamId.value = null;
});
watch([clubId, teamId], fromTheTop);

// The dialog that is open, and the player it is about.
const adding = ref(false);
const editing = ref(null);
const teamsOf = ref(null);

const saved = () => {
  adding.value = false;
  editing.value = null;
  return load();
};
const reloadTeamsPlayer = async () => {
  await load();
  teamsOf.value =
    players.value.find(p => p.id === teamsOf.value?.id) || teamsOf.value;
};

onMounted(() =>
  Promise.all([
    load(),
    loadClubs(),
    loadTeams(),
    loadSeasons(),
    loadAgeGroups(),
  ])
);
</script>
