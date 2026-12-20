<template>
  <div class="overflow-x-auto">
    <EmptyState v-if="loading" role="status">Loading bracket...</EmptyState>
    <EmptyState v-else-if="error" role="alert">{{ error }}</EmptyState>
    <EmptyState v-else-if="bracket.length === 0"
      >No play-off bracket available.</EmptyState
    >

    <template v-else>
      <section v-for="tier in bracketTiers" :key="tier" class="mb-10">
        <h3
          class="mb-3 border-b border-line pb-1 text-sm font-semibold text-fg"
        >
          {{ tier }}
        </h3>
        <div class="bracket-layout">
          <template v-for="(round, i) in ROUNDS" :key="round.id">
            <div v-if="i > 0" :class="['connector-column', round.connector]">
              <div v-for="n in round.pairs" :key="n" class="connector-pair">
                <div class="connector-line top"></div>
                <div class="connector-line bottom"></div>
                <div class="connector-merge"></div>
              </div>
            </div>
            <div>
              <h4
                class="mb-3 text-center text-xs font-semibold uppercase tracking-wider text-fg-muted"
              >
                {{ round.label }}
              </h4>
              <div :class="['flex flex-col gap-3', round.offset]">
                <PlayoffMatchup
                  v-for="s in getSlotsByRound(tier, round.id)"
                  :key="s.id"
                  :matchup="s"
                  :user="user"
                  :editing="editingSlotId === s.id"
                  @edit="editingSlotId = s.id"
                  @close="editingSlotId = null"
                  @save="saveDateTime(s, $event)"
                  @advance="advanceWinner(s)"
                  @forfeit="confirmForfeit(s, $event)"
                />
              </div>
            </div>
          </template>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import PlayoffMatchup from './table/PlayoffMatchup.vue';
import EmptyState from './ui/EmptyState.vue';

const props = defineProps({
  leagueId: { type: Number, required: true },
  seasonId: { type: Number, required: true },
  ageGroupId: { type: Number, required: true },
});

// Offsets centre each later round between the pairs that feed it.
const ROUNDS = [
  { id: 'quarterfinal', label: 'Quarter-finals' },
  {
    id: 'semifinal',
    label: 'Semi-finals',
    offset: 'sm:mt-7',
    connector: 'connector-qf-sf',
    pairs: 2,
  },
  {
    id: 'final',
    label: 'Final',
    offset: 'sm:mt-17',
    connector: 'connector-sf-final',
    pairs: 1,
  },
];

const authStore = useAuthStore();
const bracket = ref([]);
const loading = ref(false);
const error = ref(null);
const editingSlotId = ref(null);

const user = computed(() =>
  authStore.isAuthenticated.value
    ? {
        isAdmin: authStore.isAdmin.value,
        isTeamManager: authStore.isTeamManager.value,
        isClubManager: authStore.isClubManager.value,
        teamId: authStore.userTeamId.value,
        clubId: authStore.userClubId.value,
      }
    : null
);

const bracketTiers = computed(() =>
  [...new Set(bracket.value.map(s => s.bracket_tier))].sort()
);

const getSlotsByRound = (tier, round) =>
  bracket.value
    .filter(s => s.bracket_tier === tier && s.round === round)
    .sort((a, b) => a.bracket_position - b.bracket_position);

const fetchBracket = async () => {
  if (!props.leagueId || !props.seasonId || !props.ageGroupId) return;
  try {
    loading.value = true;
    error.value = null;
    const params = new URLSearchParams({
      league_id: props.leagueId,
      season_id: props.seasonId,
      age_group_id: props.ageGroupId,
    });
    const data = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/playoffs/bracket?${params}`,
      { method: 'GET' }
    );
    bracket.value = data || [];
  } catch (err) {
    error.value = err.message || 'Failed to load bracket';
  } finally {
    loading.value = false;
  }
};

// Save, then show the bracket as the server now has it.
const send = async (path, method, body, failure) => {
  try {
    await authStore.apiRequest(`${getApiBaseUrl()}${path}`, {
      method,
      body: JSON.stringify(body),
    });
    await fetchBracket();
    editingSlotId.value = null;
  } catch (err) {
    error.value = err.message || failure;
  }
};

const saveDateTime = (slot, { date, time }) => {
  const body = {};
  if (date) body.match_date = date;
  if (date && time) {
    body.scheduled_kickoff = new Date(`${date}T${time}`).toISOString();
  }
  return send(
    `/api/matches/${slot.match_id}`,
    'PATCH',
    body,
    'Failed to update date/time'
  );
};

// Managers have their own endpoints beside the admin ones.
const playoffPath = action =>
  `/api/${authStore.isAdmin.value ? 'admin/' : ''}playoffs/${action}`;

const advanceWinner = slot =>
  send(
    playoffPath('advance'),
    'POST',
    { slot_id: slot.id },
    'Failed to advance winner'
  );

const confirmForfeit = (slot, teamId) =>
  send(
    playoffPath('forfeit'),
    'POST',
    { slot_id: slot.id, forfeit_team_id: teamId },
    'Failed to declare forfeit'
  );

onMounted(fetchBracket);
watch(() => [props.leagueId, props.seasonId, props.ageGroupId], fetchBracket);
</script>

<style scoped>
/* Five columns: quarter-finals, connectors, semi-finals, connectors, final. */
.bracket-layout {
  display: grid;
  grid-template-columns:
    minmax(140px, 1fr) 32px minmax(140px, 1fr) 32px
    minmax(140px, 1fr);
  align-items: start;
  min-width: 560px;
}

/* Connector lines */
.connector-column {
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  padding-top: 1.75rem; /* align with round header */
}

.connector-pair {
  position: relative;
  flex: 1;
}

.connector-qf-sf .connector-pair {
  height: 5.5rem;
  margin-bottom: 0.5rem;
}

.connector-sf-final .connector-pair {
  height: 8.5rem;
  margin-top: 1.75rem;
}

.connector-line {
  position: absolute;
  right: 0;
  width: 50%;
  border-top: 2px solid rgb(var(--color-line));
}

.connector-line.top {
  top: 25%;
}

.connector-line.bottom {
  top: 75%;
}

.connector-merge {
  position: absolute;
  right: 0;
  top: 25%;
  height: 50%;
  border-right: 2px solid rgb(var(--color-line));
}

/* Phones: one round under another. */
@media (width < 640px) {
  .bracket-layout {
    grid-template-columns: 1fr;
    min-width: unset;
    gap: 1rem;
  }

  .connector-column {
    display: none;
  }
}
</style>
