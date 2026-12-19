<template>
  <div>
    <EmptyState v-if="failed" role="alert">
      The squad couldn't load.
      <template #actions>
        <AppButton data-testid="squad-retry" @click="$emit('retry')"
          >Try again</AppButton
        >
      </template>
    </EmptyState>
    <EmptyState v-else-if="squad === undefined" role="status">
      Loading squad...
    </EmptyState>

    <!-- Nobody has added one. Not the same as a squad with no players. -->
    <EmptyState
      v-else-if="!lines.length"
      invite
      title="No squad added yet"
      data-testid="no-squad"
    >
      Fixtures and results come in by themselves. Players appear here once a
      manager adds the squad.
      <template #actions>
        <AppButton variant="primary" @click="roles.open()"
          >How to run this team</AppButton
        >
      </template>
    </EmptyState>

    <template v-else>
      <div class="squad-top">
        <p class="squad-count" data-testid="squad-count">{{ countLabel }}</p>
        <div v-if="slots" class="squad-views" role="group" aria-label="Show as">
          <AppChip :selected="!onPitch" @click="$emit('show', 'squad')"
            >Cards</AppChip
          >
          <AppChip
            :selected="onPitch"
            data-testid="show-pitch"
            @click="$emit('show', 'pitch')"
            >Pitch</AppChip
          >
        </div>
      </div>
      <SquadPitch
        v-if="onPitch"
        :slots="slots"
        :formation="lineup.formation"
        :matches="lineup.matches"
        :kit="kit"
      />
      <template v-else>
        <section v-for="line in lines" :key="line.key" class="squad-line">
          <h3 v-if="line.title">{{ line.title }}</h3>
          <div class="squad-grid">
            <SquadCard
              v-for="p in line.players"
              :key="p.player_id ?? p.user_id"
              :player="p"
              :kit="kit"
              :is-you="!!p.user_id && p.user_id === viewerId"
              :season="season"
              @open="$emit('view-player', { id: $event })"
              @need-stats="$emit('need-stats')"
            />
          </div>
        </section>
      </template>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import { useManagerRolesPage } from '@/composables/useManagerRolesPage';
import { pitchSlots, squadByLine } from '@/utils/myClub';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import SquadCard from './SquadCard.vue';
import SquadPitch from './SquadPitch.vue';

const props = defineProps({
  // undefined while loading, null when nobody has added one.
  squad: { type: Array, default: undefined },
  failed: { type: Boolean, default: false },
  kit: { type: Object, required: true },
  viewerId: { type: String, default: null },
  // GET /api/teams/{id}/usual-lineup, or null: no lineup saved, or not loaded.
  lineup: { type: Object, default: null },
  // Show the pitch. Cards are shown when there is no lineup to draw.
  pitch: { type: Boolean, default: false },
  // See SquadCard `season`.
  season: { type: Array, default: undefined },
});
defineEmits(['retry', 'view-player', 'show', 'need-stats']);

const roles = useManagerRolesPage();
const lines = computed(() => squadByLine(props.squad));
const slots = computed(() => pitchSlots(props.lineup, props.squad));
const onPitch = computed(() => props.pitch && !!slots.value);
const countLabel = computed(() =>
  props.squad.length === 1 ? '1 player' : `${props.squad.length} players`
);
</script>

<style scoped>
.squad-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 16px;
}

.squad-views {
  display: flex;
  gap: 8px;
}

.squad-count {
  margin: 0;
  font-size: 15px;
  color: rgb(var(--color-fg-muted));
}

.squad-line {
  margin-bottom: 28px;
}

.squad-line h3 {
  margin: 0 0 12px;
  font-size: 18px;
  font-weight: 800;
  color: rgb(var(--color-fg));
}

.squad-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 14px;
}

@media (max-width: 480px) {
  .squad-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
}
</style>
