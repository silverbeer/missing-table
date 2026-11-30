<template>
  <!--
    One team's starting lineup, read-only (SB-1915): what a fan sees once a
    manager has set it. Drawn on the same dark pitch as live scoring.
  -->
  <div data-testid="lineup-pitch">
    <div
      v-if="!hasLineup"
      class="text-slate-300 text-sm text-center py-6"
      data-testid="lineup-not-set"
    >
      No lineup set for {{ teamName }} yet.
    </div>
    <template v-else>
      <p
        class="m-0 mb-2 text-xs font-semibold text-slate-300"
        data-testid="lineup-formation"
      >
        Formation {{ lineup.formation_name }}
      </p>
      <FormationField
        :formation="lineup.formation_name"
        :assignments="lineup.positions"
        :sport-type="sportType"
        readonly
      />
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import FormationField from '../live/FormationField.vue';

const props = defineProps({
  /** GET /api/matches/{id}/lineup/{team}: formation_name + positions, or null. */
  lineup: { type: Object, default: null },
  teamName: { type: String, default: '' },
  sportType: { type: String, default: 'soccer' },
});

const hasLineup = computed(
  () =>
    Boolean(props.lineup?.formation_name) &&
    (props.lineup?.positions?.length || 0) > 0
);
</script>
