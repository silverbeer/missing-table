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
      <p class="squad-count" data-testid="squad-count">{{ countLabel }}</p>
      <section v-for="line in lines" :key="line.key" class="squad-line">
        <h3 v-if="line.title">{{ line.title }}</h3>
        <div class="squad-grid">
          <SquadCard
            v-for="p in line.players"
            :key="p.player_id ?? p.user_id"
            :player="p"
            :kit="kit"
            :is-you="!!p.user_id && p.user_id === viewerId"
            @open="$emit('view-player', { id: $event })"
          />
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import { useManagerRolesPage } from '@/composables/useManagerRolesPage';
import { squadByLine } from '@/utils/myClub';
import AppButton from '@/components/ui/AppButton.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import SquadCard from './SquadCard.vue';

const props = defineProps({
  // undefined while loading, null when nobody has added one.
  squad: { type: Array, default: undefined },
  failed: { type: Boolean, default: false },
  kit: { type: Object, required: true },
  viewerId: { type: String, default: null },
});
defineEmits(['retry', 'view-player']);

const roles = useManagerRolesPage();
const lines = computed(() => squadByLine(props.squad));
const countLabel = computed(() =>
  props.squad.length === 1 ? '1 player' : `${props.squad.length} players`
);
</script>

<style scoped>
.squad-count {
  margin: 0 0 16px;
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
