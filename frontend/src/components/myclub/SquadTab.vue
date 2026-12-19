<template>
  <div>
    <p v-if="failed" class="squad-note" role="alert">
      The squad couldn't load.
      <button type="button" class="squad-retry" @click="$emit('retry')">
        Try again
      </button>
    </p>
    <p v-else-if="squad === undefined" class="squad-note" role="status">
      Loading squad...
    </p>

    <!-- Nobody has added one. Not the same as a squad with no players. -->
    <div v-else-if="!lines.length" class="squad-empty" data-testid="no-squad">
      <h3>No squad added yet</h3>
      <p>
        Fixtures and results come in by themselves. Players appear here once a
        manager adds the squad.
      </p>
      <button type="button" class="squad-cta" @click="roles.open()">
        How to run this team
      </button>
    </div>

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
.squad-count,
.squad-note {
  margin: 0 0 16px;
  font-size: 15px;
  color: rgb(var(--color-fg-muted));
}

.squad-retry {
  min-height: 44px;
  padding: 0 8px;
  border: 0;
  background: none;
  color: rgb(var(--color-fg));
  font-weight: 700;
  text-decoration: underline;
  cursor: pointer;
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

.squad-empty {
  padding: 36px 24px;
  border: 2px dashed rgb(var(--color-line));
  border-radius: 20px;
  background: rgb(var(--color-card));
  text-align: center;
}

.squad-empty h3 {
  margin: 0;
  font-size: 22px;
  font-weight: 800;
  color: rgb(var(--color-fg));
}

.squad-empty p {
  max-width: 460px;
  margin: 10px auto 20px;
  font-size: 15px;
  line-height: 1.5;
  color: rgb(var(--color-fg-muted));
}

.squad-cta {
  min-height: 48px;
  padding: 0 22px;
  border: 0;
  border-radius: 999px;
  background: rgb(var(--color-fg));
  color: rgb(var(--color-card));
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
}

@media (max-width: 480px) {
  .squad-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
}
</style>
