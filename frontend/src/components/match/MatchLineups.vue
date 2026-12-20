<template>
  <section data-testid="lineup-section">
    <EmptyState v-if="loading" role="status">Loading lineups...</EmptyState>
    <template v-else>
      <!-- A manager with no roster for either team: say what to do -->
      <p
        v-if="needsSquad"
        class="m-0 mb-3 text-fg-muted text-sm"
        data-testid="no-roster-message"
      >
        Neither team has a squad yet. Add players to a team squad to set
        lineups.
      </p>
      <div class="mb-3 grid grid-cols-2 gap-2" role="group" aria-label="Team">
        <AppChip
          v-for="t in teams"
          :key="t.side"
          block
          :selected="activeSide === t.side"
          :data-testid="`lineup-tab-${t.side}`"
          @click="activeSide = t.side"
          ><span class="max-w-full truncate font-semibold">{{
            t.name
          }}</span></AppChip
        >
      </div>

      <!-- The pitch is drawn dark in both themes, as in live scoring. -->
      <div class="rounded-lg bg-brand-900 p-2 sm:p-4">
        <template v-for="t in teams" :key="t.side">
          <div v-if="activeSide === t.side">
            <template v-if="t.canEdit">
              <div
                v-if="!t.roster.length"
                class="text-white/75 text-sm text-center py-4"
                :data-testid="`no-roster-${t.side}`"
              >
                No squad available for {{ t.name }}.
              </div>
              <LineupManager
                v-else
                :team-id="t.id"
                :team-name="t.name"
                :roster="t.roster"
                :initial-lineup="t.lineup"
                :saving="saving"
                :sport-type="sportType"
                @save="$emit('save', t.id, $event)"
              />
            </template>
            <LineupPitch
              v-else
              :lineup="t.lineup"
              :team-name="t.name"
              :sport-type="sportType"
            />
          </div>
        </template>
      </div>
    </template>
  </section>
</template>

<script setup>
import { ref } from 'vue';
import LineupManager from '../live/LineupManager.vue';
import AppChip from '../ui/AppChip.vue';
import EmptyState from '../ui/EmptyState.vue';
import LineupPitch from './LineupPitch.vue';

/**
 * Both starting lineups before kick-off (SB-1915), one at a time. A manager
 * edits their own; everyone else sees it on the pitch.
 */
defineProps({
  // [{ side, id, name, roster, lineup, canEdit }]
  teams: { type: Array, required: true },
  loading: { type: Boolean, default: false },
  // A manager is looking and neither team has players yet.
  needsSquad: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
  sportType: { type: String, required: true },
});
defineEmits(['save']);

const activeSide = ref('home');
</script>
