<template>
  <!-- Knockout brackets of a large tournament (SB-1986). The page cannot hold
       every match, so the brackets are listed from the server and one
       bracket's matches are loaded at a time. -->
  <div data-testid="large-bracket">
    <div
      v-if="listLoading"
      class="h-64 rounded-lg border border-line bg-surface-alt/60 animate-pulse"
      aria-busy="true"
      aria-label="Loading brackets"
    ></div>

    <div
      v-else-if="listError"
      class="text-center py-10 text-fg-muted"
      data-testid="large-bracket-error"
    >
      Could not load the brackets.
      <button
        type="button"
        class="ml-1 underline text-brand-600 dark:text-brand-400"
        @click="loadList"
      >
        Try again
      </button>
    </div>

    <div
      v-else-if="brackets.length === 0"
      class="text-center py-10 text-fg-muted"
      data-testid="large-bracket-none"
    >
      This tournament has no knockout brackets yet.
    </div>

    <template v-else>
      <div class="mb-4 flex flex-col gap-3">
        <div
          v-if="bracketAges.length > 1"
          role="group"
          aria-label="Age group"
          class="flex gap-1 overflow-x-auto"
        >
          <button
            v-for="ag in bracketAges"
            :key="ag.id"
            type="button"
            :aria-pressed="ag.id === ageGroupId ? 'true' : 'false'"
            data-testid="large-bracket-age"
            :class="chipClass(ag.id === ageGroupId)"
            @click="selectAge(ag.id)"
          >
            {{ ag.name }}
          </button>
        </div>
        <div class="flex items-start gap-2">
          <div
            role="group"
            aria-label="Bracket"
            class="flex flex-wrap gap-1.5 flex-1 min-w-0"
          >
            <button
              v-for="b in agesBrackets"
              :key="b.group"
              type="button"
              :aria-pressed="b.group === group ? 'true' : 'false'"
              :data-group="b.group"
              data-testid="large-bracket-group"
              :class="chipClass(b.group === group)"
              @click="group = b.group"
            >
              {{ b.group }}
              <span
                v-if="myTeamId != null && b.team_ids.includes(myTeamId)"
                class="ml-1 text-[10px] font-semibold uppercase tracking-wide opacity-80"
                >Yours</span
              >
            </button>
          </div>
          <!-- SB-2088: share this bracket as an Instagram card. -->
          <button
            v-if="shareCard"
            type="button"
            class="shrink-0 h-9 px-3 rounded-full text-sm font-semibold border border-brand-600 text-brand-600 bg-card hover:bg-brand-50 dark:border-brand-400 dark:text-brand-400 dark:hover:bg-brand-900/30 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-brand-500"
            data-testid="large-bracket-share"
            @click="shareOpen = true"
          >
            Share
          </button>
        </div>
      </div>

      <div
        v-if="matchesError"
        class="text-center py-10 text-fg-muted"
        data-testid="large-bracket-matches-error"
      >
        Could not load this bracket.
        <button
          type="button"
          class="ml-1 underline text-brand-600 dark:text-brand-400"
          @click="loadMatches"
        >
          Try again
        </button>
      </div>
      <div
        v-else-if="matchesLoading && matches.length === 0"
        class="h-64 rounded-lg border border-line bg-surface-alt/60 animate-pulse"
        aria-busy="true"
        aria-label="Loading bracket"
      ></div>
      <TournamentBracket
        v-else
        :class="matchesLoading ? 'opacity-60 transition-opacity' : ''"
        :matches="matches"
        :motd-match-ids="motdMatchIds"
        :highlight-team-id="myTeamId"
        @match-click="m => m && emit('select-match', m)"
      />
    </template>

    <IgBracketModal
      v-if="shareCard"
      :open="shareOpen"
      :card="shareCard"
      :subject="shareSubject"
      :file-name="shareFileName"
      :tournament-id="tournamentId"
      :age-group-id="ageGroupId"
      :group="group"
      @close="shareOpen = false"
    />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import TournamentBracket from './TournamentBracket.vue';
import IgBracketModal from './IgBracketModal.vue';
import { bracketCard } from '../utils/bracketLayout';
import { pickBracket, pickBracketAge } from '../utils/tournamentBrackets';

const props = defineProps({
  tournamentId: { type: Number, required: true },
  // [{ id, name }] — the tournament's age groups, for names and order.
  ageGroups: { type: Array, default: () => [] },
  // The list view's age group, opened first when it has a bracket.
  initialAgeGroupId: { type: Number, default: null },
  myTeamId: { type: Number, default: null },
  motdMatchIds: { type: Array, default: () => [] },
  // For the share card's header (SB-2088).
  tournamentName: { type: String, default: null },
});

const emit = defineEmits(['select-match']);

const authStore = useAuthStore();
const base = () => `${getApiBaseUrl()}/api/tournaments/${props.tournamentId}`;

const brackets = ref([]);
const listLoading = ref(true);
const listError = ref(false);
const ageGroupId = ref(null);
const group = ref(null);
const matches = ref([]);
const matchesLoading = ref(false);
const matchesError = ref(false);
const shareOpen = ref(false);

// Ages with at least one bracket, in the tournament's age order.
const bracketAges = computed(() => {
  const withBrackets = new Set(brackets.value.map(b => b.age_group_id));
  return props.ageGroups.filter(ag => withBrackets.has(ag.id));
});

const agesBrackets = computed(() =>
  brackets.value.filter(b => b.age_group_id === ageGroupId.value)
);

const ageName = computed(
  () => props.ageGroups.find(ag => ag.id === ageGroupId.value)?.name ?? null
);

// The share card for the bracket on screen; null until its matches load.
const shareCard = computed(() =>
  matchesLoading.value || matchesError.value || !matches.value.length
    ? null
    : bracketCard(matches.value, {
        tournamentName: props.tournamentName,
        ageGroup: ageName.value,
        group: group.value,
      })
);
const shareSubject = computed(() =>
  [ageName.value, group.value].filter(Boolean).join(' · ')
);
const shareFileName = computed(
  () =>
    `${shareSubject.value || 'bracket'}`
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '') + '.png'
);

const chipClass = active => [
  'shrink-0 h-9 px-3 rounded-full text-sm font-semibold border focus:outline-hidden focus-visible:ring-2 focus-visible:ring-brand-500',
  active
    ? 'bg-brand-600 border-brand-600 text-white dark:bg-brand-500 dark:border-brand-500'
    : 'bg-card border-line text-fg hover:border-brand-400',
];

const selectAge = id => {
  ageGroupId.value = id;
  group.value = pickBracket(agesBrackets.value, props.myTeamId)?.group ?? null;
};

const loadList = async () => {
  listLoading.value = true;
  listError.value = false;
  try {
    const result = await authStore.apiRequest(`${base()}/brackets`, {
      method: 'GET',
    });
    brackets.value = result?.brackets ?? [];
    const age = pickBracketAge(
      brackets.value,
      bracketAges.value.map(ag => ag.id),
      props.initialAgeGroupId,
      props.myTeamId
    );
    if (age != null) selectAge(age);
  } catch {
    listError.value = true;
  } finally {
    listLoading.value = false;
  }
};

// Only the newest request lands: switching brackets quickly must not show
// the one before.
let seq = 0;

const loadMatches = async () => {
  if (ageGroupId.value == null || group.value == null) {
    matches.value = [];
    return;
  }
  const mine = ++seq;
  matchesLoading.value = true;
  matchesError.value = false;
  const params = new URLSearchParams({
    age_group_id: ageGroupId.value,
    group: group.value,
    // A bracket is at most 31 matches; one page holds it whole.
    limit: '200',
  });
  try {
    const page = await authStore.apiRequest(`${base()}/matches?${params}`, {
      method: 'GET',
    });
    if (mine !== seq) return;
    matches.value = page?.matches ?? [];
  } catch {
    if (mine !== seq) return;
    matchesError.value = true;
  } finally {
    if (mine === seq) matchesLoading.value = false;
  }
};

watch([ageGroupId, group], () => {
  matches.value = [];
  loadMatches();
});
watch(() => props.tournamentId, loadList, { immediate: true });

defineExpose({ reload: loadMatches });
</script>
