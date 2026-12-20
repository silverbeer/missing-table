<template>
  <section class="rounded-lg border border-line">
    <button
      type="button"
      class="flex min-h-[48px] w-full items-center gap-3 rounded-lg px-4 text-left font-semibold hover:bg-surface-alt focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-400"
      :aria-expanded="open"
      data-testid="lineup-toggle"
      @click="toggle"
    >
      <span aria-hidden="true">{{ open ? '−' : '+' }}</span>
      Lineup
    </button>

    <div v-if="open" class="space-y-3 p-3">
      <TeamPicker v-model="teamId" :teams="teams" label="Team's lineup" />

      <EmptyState v-if="loading" role="status">Loading lineups…</EmptyState>
      <EmptyState v-else-if="loadError" role="alert" data-testid="lineup-error">
        {{ loadError }}
        <template #actions>
          <AppButton data-testid="lineup-retry" @click="$emit('load')"
            >Retry</AppButton
          >
        </template>
      </EmptyState>

      <!-- After kick-off the saved lineup is who started: subs and moves are
           events (SB-2119). It can still be corrected, with a warning. -->
      <div
        v-else-if="locked"
        class="space-y-3 text-center"
        data-testid="kickoff-xi"
      >
        <p class="text-sm text-fg-muted">
          Kick-off XI — use Subs for changes during the match
        </p>
        <FormationField
          :formation="team.lineup.formation_name"
          :assignments="kickoffXi"
          :roster="team.roster"
          :sport-type="sportType"
          readonly
        />
        <AppButton data-testid="edit-kickoff-xi" @click="editing = true"
          >Edit kick-off XI</AppButton
        >
      </div>
      <template v-else>
        <AppNotice
          v-if="matchState.kickoff_time && hasLineup"
          tone="warning"
          data-testid="kickoff-warning"
        >
          Changes here rewrite the kick-off lineup. For a sub, use Subs.
        </AppNotice>
        <!-- Keyed: each team starts from its own saved lineup. -->
        <LineupManager
          :key="team.id"
          :team-id="team.id"
          :team-name="team.name"
          :age-group-name="matchState.age_group_name"
          :roster="team.roster"
          :initial-lineup="team.lineup"
          :saving="saving"
          :sport-type="sportType"
          @save="save"
        />
      </template>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import { ask, tell } from '@/composables/useMessages';
import { eligibilityQuestion, flaggedInLineup } from '@/utils/sendingOff';
import FormationField from './FormationField.vue';
import LineupManager from './LineupManager.vue';
import TeamPicker from './TeamPicker.vue';

/**
 * Both teams' lineups, folded away until somebody wants them. Before kick-off
 * this sets who starts; after it, it shows who did.
 */
const props = defineProps({
  matchState: { type: Object, required: true },
  // From useLiveSquads.
  teams: { type: Array, required: true },
  loading: { type: Boolean, default: false },
  loadError: { type: String, default: null },
  sportType: { type: String, default: 'soccer' },
  // (teamId, formationName, positions) => {success, error}
  saveLineup: { type: Function, default: null },
  // (teamId) => {previous_match, players} | null (SB-2116).
  fetchSuspensionRisk: { type: Function, default: null },
});
const emit = defineEmits(['load']);

const open = ref(false);
const editing = ref(false);
const saving = ref(false);
const teamId = ref(props.matchState.home_team_id);

const toggle = () => {
  open.value = !open.value;
  if (open.value) emit('load');
};

const team = computed(
  () => props.teams.find(t => t.id === teamId.value) || props.teams[0]
);
const hasLineup = computed(
  () => (team.value.lineup?.positions || []).length > 0
);
// A team with no lineup can still set one late: without it there is nothing to
// make a sub against.
const locked = computed(
  () => !editing.value && !!props.matchState.kickoff_time && hasLineup.value
);
const kickoffXi = computed(() =>
  team.value.lineup.positions.map(p => {
    const player = team.value.roster.find(r => r.id === p.player_id);
    return {
      player_id: p.player_id,
      position: p.position,
      jersey_number: p.jersey_number || player?.jersey_number,
      display_name: p.display_name || player?.display_name || '',
    };
  })
);

// Before kick-off, ask about anyone sent off in the team's last match: what a
// red costs differs by competition, so MT asks rather than decides (SB-2118).
const eligible = async (id, positions) => {
  if (props.matchState.kickoff_time || !props.fetchSuspensionRisk) {
    return positions;
  }
  const risk = await props.fetchSuspensionRisk(id);
  const out = new Set();
  for (const player of flaggedInLineup(risk, positions)) {
    if (!(await ask(eligibilityQuestion(player, risk.previous_match)))) {
      out.add(player.player_id);
    }
  }
  return positions.filter(p => !out.has(p.player_id));
};

const FAILED = 'Failed to save lineup. Check your connection and try again.';
const save = async lineup => {
  if (!props.saveLineup) return;
  const id = team.value.id;
  saving.value = true;
  try {
    const result = await props.saveLineup(
      id,
      lineup.formation_name,
      await eligible(id, lineup.positions)
    );
    if (result.success) editing.value = false;
    else tell(result.error || FAILED, 'danger');
  } catch (err) {
    console.error('Error saving lineup:', err);
    tell(err.message || FAILED, 'danger');
  } finally {
    saving.value = false;
  }
};
</script>
