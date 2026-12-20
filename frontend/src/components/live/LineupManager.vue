<template>
  <div class="space-y-5 rounded-lg bg-card p-4 text-fg">
    <AppField label="Formation" :for="`formation-${teamId}`">
      <AppSelect
        :id="`formation-${teamId}`"
        :model-value="formation"
        class="w-full"
        data-testid="lineup-formation-select"
        @update:model-value="changeFormation"
      >
        <option
          v-for="opt in getFormationOptions(sportType)"
          :key="opt.value"
          :value="opt.value"
        >
          {{ opt.label }}
        </option>
      </AppSelect>
    </AppField>

    <!-- A wrapper, for the gap: the pitch sets its own margin. -->
    <div>
      <FormationField
        :formation="formation"
        :assignments="assignments"
        :roster="roster"
        :sport-type="sportType"
        :warn-positions="outOfPositionSlots(roster, assignments)"
        @position-clicked="openSlot = $event"
      />
    </div>

    <section class="rounded-lg bg-surface-alt p-3" data-testid="lineup-bench">
      <h4 class="mb-2 text-sm font-semibold">Bench ({{ benchSize }})</h4>
      <!-- "No squad for this age group" is not "everyone is on the pitch"
           (SB-68). -->
      <div v-if="!roster.length" data-testid="lineup-empty-no-roster">
        <p class="text-sm font-semibold text-warning">
          No squad set
          <template v-if="ageGroupName"> for {{ ageGroupName }}</template>
          <template v-if="teamName"> on {{ teamName }} </template>
        </p>
        <p class="mt-1 text-xs text-fg-muted">
          Live scoring still works: use "Other player" when recording events, or
          set up the squad via Profile → My Club.
        </p>
      </div>
      <p v-else-if="!benchSize" class="text-sm text-fg-muted">
        All players assigned
      </p>
      <div v-else class="space-y-3">
        <div v-for="group in bench" :key="group.key">
          <h5
            class="mb-1.5 text-xs font-semibold uppercase tracking-wide text-fg-muted"
            data-testid="bench-group"
          >
            {{ group.label }}
          </h5>
          <ul class="flex flex-wrap gap-2">
            <li
              v-for="player in group.players"
              :key="player.id"
              class="rounded border border-line bg-card px-2.5 py-1 text-sm"
            >
              #{{ player.jersey_number }} {{ player.display_name }}
              <span class="text-xs text-fg-muted">{{
                parsePositions(player.positions).join(' ')
              }}</span>
            </li>
          </ul>
        </div>
      </div>
    </section>

    <div class="flex flex-wrap justify-end gap-3">
      <AppButton
        :disabled="!assignments.length || saving"
        data-testid="lineup-clear"
        @click="change([])"
        >Clear All</AppButton
      >
      <AppButton
        :disabled="!benchSize || !openSlots || saving"
        title="Fill open slots with best-fit players"
        data-testid="lineup-auto-fill"
        @click="change(autoFill(slots, roster, assignments))"
        >Auto-fill</AppButton
      >
      <AppButton
        variant="primary"
        :disabled="
          !lineupChanged(initialLineup, formation, assignments) || saving
        "
        data-testid="lineup-save"
        @click="save"
        >{{ saving ? 'Saving…' : 'Save Lineup' }}</AppButton
      >
    </div>

    <SlotPlayerDialog
      v-if="openSlot"
      :slot-code="openSlot"
      :options="playersForSlot(roster, assignments, openSlot)"
      :taken="assignments.some(a => a.position === openSlot)"
      @pick="put(assignmentFor($event, openSlot))"
      @number="put(assignmentForNumber(roster, $event, openSlot))"
      @clear="clearSlot"
      @close="openSlot = null"
    />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppField from '@/components/ui/AppField.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { getDefaultFormation, getFormationOptions } from '@/config/formations';
import { parsePositions } from '@/constants/positions';
import {
  assignmentFor,
  assignmentForNumber,
  assignmentsFrom,
  autoFill,
  benchGroups,
  lineupChanged,
  outOfPositionSlots,
  place,
  playersForSlot,
  slotsOf,
} from '@/utils/lineup';
import FormationField from './FormationField.vue';
import SlotPlayerDialog from './SlotPlayerDialog.vue';

/**
 * Pick a team's starting lineup: before kick-off on the match page, or in live
 * scoring. It only picks; the parent saves. The rules are in utils/lineup.js.
 */
const props = defineProps({
  teamId: { type: Number, required: true },
  teamName: { type: String, default: '' },
  // Names the squad that is missing, when one is (SB-68).
  ageGroupName: { type: String, default: '' },
  roster: { type: Array, default: () => [] },
  // What is saved: { formation_name, positions }, or null.
  initialLineup: { type: Object, default: null },
  saving: { type: Boolean, default: false },
  sportType: { type: String, default: 'soccer' },
});
const emit = defineEmits(['save', 'change']);

const formation = ref('');
const assignments = ref([]);
// The slot being filled, while its dialog is open.
const openSlot = ref(null);

const slots = computed(() => slotsOf(formation.value, props.sportType));
const openSlots = computed(
  () =>
    slots.value.filter(
      s => !assignments.value.some(a => a.position === s.position)
    ).length
);
const bench = computed(() => benchGroups(props.roster, assignments.value));
const benchSize = computed(() =>
  bench.value.reduce((sum, group) => sum + group.players.length, 0)
);

const start = () => {
  formation.value =
    props.initialLineup?.formation_name || getDefaultFormation(props.sportType);
  assignments.value = assignmentsFrom(props.initialLineup, props.roster);
};
watch(() => props.initialLineup, start, { immediate: true });
// The squad often lands after the lineup, and has the names.
watch(
  () => props.roster,
  () => props.initialLineup && start()
);

const change = next => {
  assignments.value = next;
  openSlot.value = null;
  emit('change', { formation_name: formation.value, positions: next });
};
const put = assignment => change(place(assignments.value, assignment));
const clearSlot = () =>
  change(assignments.value.filter(a => a.position !== openSlot.value));
// A slot the new formation does not have loses its player.
const changeFormation = next => {
  formation.value = next;
  change(
    assignments.value.filter(a =>
      slots.value.some(s => s.position === a.position)
    )
  );
};

const save = () =>
  emit('save', {
    formation_name: formation.value,
    positions: assignments.value.map(({ player_id, position }) => ({
      player_id,
      position,
    })),
  });
</script>
