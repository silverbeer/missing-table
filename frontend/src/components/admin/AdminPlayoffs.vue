<template>
  <AdminPage
    title="Play-offs Management"
    testid="admin-playoffs"
    :loading="chosen && loading"
    :error="error"
    :empty="!chosen"
    empty-title="Nothing chosen yet"
    empty-text="Select a league, season, and age group to manage play-offs."
    @retry="load"
  >
    <template #actions>
      <AppSelect v-model="pick.league_id" aria-label="League">
        <option value="">Select League</option>
        <option v-for="l in leagues" :key="l.id" :value="l.id">
          {{ l.name }}
        </option>
      </AppSelect>
      <AppSelect v-model="pick.season_id" aria-label="Season">
        <option value="">Select Season</option>
        <option v-for="s in seasons" :key="s.id" :value="s.id">
          {{ s.name }}
        </option>
      </AppSelect>
      <AppSelect v-model="pick.age_group_id" aria-label="Age group">
        <option value="">Select Age Group</option>
        <option v-for="a in ageGroups" :key="a.id" :value="a.id">
          {{ a.name }}
        </option>
      </AppSelect>
    </template>

    <template v-if="bracket.length">
      <div class="mb-4 flex justify-end">
        <AppButton variant="danger" :disabled="busy" @click="reset">{{
          busy ? 'Working…' : 'Reset Bracket'
        }}</AppButton>
      </div>
      <section v-for="tier in tiers" :key="tier" class="mb-8">
        <h3 class="mb-3 text-lg font-bold">{{ tier }}</h3>
        <div class="grid gap-6 md:grid-cols-3">
          <div
            v-for="round in ROUNDS"
            :key="round.id"
            class="flex flex-col gap-4"
          >
            <h4
              class="text-xs font-semibold uppercase tracking-wide text-fg-muted"
            >
              {{ round.name }}
            </h4>
            <div class="flex flex-1 flex-col justify-around gap-4">
              <BracketSlotCard
                v-for="slot in slotsIn(tier, round.id)"
                :key="slot.id"
                :bracket-slot="slot"
                :action-loading="busy"
                @advance="advance"
                @updated="load"
              />
            </div>
          </div>
        </div>
      </section>
    </template>
    <template v-else>
      <p class="mb-6 text-center text-fg-muted">
        No play-off bracket exists for this selection.
      </p>
      <AppNotice v-if="!divisions"
        >The divisions could not be loaded. Please refresh the page.</AppNotice
      >
      <!-- Keyed: another league starts with its own divisions. -->
      <BracketSetup
        v-else-if="leagueDivisions.length >= 2"
        :key="pick.league_id"
        :divisions="leagueDivisions"
        :busy="busy"
        @generate="generate"
      />
      <AppNotice v-else tone="warning"
        >This league needs at least 2 divisions to generate a play-off
        bracket.</AppNotice
      >
    </template>
  </AdminPage>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { ask, tell } from '@/composables/useMessages';
import { useReferenceList } from '@/composables/useReferenceList';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import AdminPage from './AdminPage.vue';
import BracketSetup from './BracketSetup.vue';
import BracketSlotCard from './BracketSlotCard.vue';

const ROUNDS = [
  { id: 'quarterfinal', name: 'Quarter-finals' },
  { id: 'semifinal', name: 'Semi-finals' },
  { id: 'final', name: 'Final' },
];

const authStore = useAuthStore();
const api = getApiBaseUrl();

const { list: leagues, load: loadLeagues } = useReferenceList('leagues');
const { list: seasons, load: loadSeasons } = useReferenceList('seasons');
const { list: ageGroups, load: loadAgeGroups } = useReferenceList('age-groups');
const { list: divisions, load: loadDivisions } = useReferenceList('divisions');

const pick = reactive({ league_id: '', season_id: '', age_group_id: '' });
const chosen = computed(
  () => !!(pick.league_id && pick.season_id && pick.age_group_id)
);
const leagueDivisions = computed(() =>
  (divisions.value || []).filter(d => d.league_id === pick.league_id)
);

const bracket = ref([]);
const loading = ref(false);
const error = ref(null);
const busy = ref(false);

// An answer for an earlier choice must not land last.
let asked = 0;
const load = async () => {
  const mine = ++asked;
  error.value = null;
  if (!chosen.value) return;
  loading.value = !bracket.value.length;
  try {
    const answer = await authStore.apiRequest(
      `${api}/api/playoffs/bracket?${new URLSearchParams(pick)}`
    );
    if (mine === asked) bracket.value = answer || [];
  } catch (err) {
    // Not "no bracket": that would offer to make a second one.
    if (mine === asked) error.value = err.message;
  } finally {
    if (mine === asked) loading.value = false;
  }
};
watch(pick, () => {
  bracket.value = [];
  load();
});

const tiers = computed(() =>
  [...new Set(bracket.value.map(s => s.bracket_tier))].sort()
);
const slotsIn = (tier, round) =>
  bracket.value
    .filter(s => s.bracket_tier === tier && s.round === round)
    .sort((a, b) => a.bracket_position - b.bracket_position);

const change = async (request, done, failed) => {
  busy.value = true;
  try {
    const answer = await request();
    tell(done, 'success');
    return answer;
  } catch (err) {
    tell(err.message || failed, 'danger');
    return null;
  } finally {
    busy.value = false;
  }
};

const generate = async setup => {
  const made = await change(
    () =>
      authStore.apiRequest(`${api}/api/admin/playoffs/generate`, {
        method: 'POST',
        body: JSON.stringify({ ...pick, ...setup }),
      }),
    'Play-off bracket generated.',
    'Could not generate the bracket.'
  );
  if (made) bracket.value = made;
};

const advance = async slotId => {
  await change(
    () =>
      authStore.apiRequest(`${api}/api/admin/playoffs/advance`, {
        method: 'POST',
        body: JSON.stringify({ slot_id: slotId }),
      }),
    'Winner advanced.',
    'Could not advance the winner.'
  );
  await load();
};

const reset = async () => {
  const yes = await ask({
    title: 'Delete the whole bracket?',
    message:
      'The bracket and all its play-off matches will be deleted. This cannot be undone.',
    confirmText: 'Delete',
    danger: true,
  });
  if (!yes) return;
  await change(
    () =>
      authStore.apiRequest(
        `${api}/api/admin/playoffs/bracket?${new URLSearchParams(pick)}`,
        { method: 'DELETE' }
      ),
    'Bracket deleted.',
    'Could not delete the bracket.'
  );
  await load();
};

onMounted(() =>
  Promise.all([loadLeagues(), loadSeasons(), loadAgeGroups(), loadDivisions()])
);
</script>
