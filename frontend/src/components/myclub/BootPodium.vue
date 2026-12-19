<template>
  <ol
    class="podium"
    :style="{ background: kit.base, color: kit.ink }"
    data-testid="podium"
  >
    <li
      v-for="p in places"
      :key="p.player_id"
      class="podium-place"
      :class="`podium-place--${p.place}`"
    >
      <KitShirt
        class="podium-shirt"
        :kit="{ base: p.metal, trim: p.metal, ink: '#0F172A' }"
        :number="p.jersey_number"
      />
      <span class="podium-name">{{ p.name }}</span>
      <span class="podium-block" :style="{ background: p.metal }">
        <span class="podium-value">{{ p.value }}</span>
        <span class="podium-stat">{{ label }}</span>
      </span>
    </li>
  </ol>
</template>

<script setup>
import { computed } from 'vue';
import KitShirt from './KitShirt.vue';

const METALS = ['#F2C94C', '#C9D1DC', '#E0A070'];

const props = defineProps({
  // Leaders best first, at most three: { player_id, jersey_number, name, value }
  leaders: { type: Array, required: true },
  label: { type: String, required: true },
  kit: { type: Object, required: true },
});

const places = computed(() =>
  props.leaders.map((p, i) => ({ ...p, place: i + 1, metal: METALS[i] }))
);
</script>

<style scoped>
/* In the markup the list runs first, second, third; on screen the winner
   stands in the middle. */
.podium {
  display: flex;
  gap: 10px;
  align-items: flex-end;
  justify-content: center;
  margin: 0 0 20px;
  padding: 24px 12px 0;
  border-radius: 20px;
  list-style: none;
}

.podium-place {
  flex: 0 1 190px;
  min-width: 0;
  text-align: center;
}

.podium-place--1 {
  order: 2;
}

.podium-place--2 {
  order: 1;
}

.podium-place--3 {
  order: 3;
}

.podium-shirt {
  max-width: 110px;
  margin: 0 auto;
}

.podium-name {
  display: block;
  margin: 8px 0 10px;
  overflow: hidden;
  font-size: 16px;
  font-weight: 800;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.podium-block {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  border-radius: 12px 12px 0 0;
  color: #0f172a;
}

.podium-place--1 .podium-block {
  height: 132px;
}

.podium-place--2 .podium-block {
  height: 98px;
}

.podium-place--3 .podium-block {
  height: 80px;
}

.podium-value {
  font-size: 40px;
  font-weight: 900;
  line-height: 1;
}

.podium-stat {
  margin-top: 4px;
  font-size: 13px;
  font-weight: 700;
}
</style>
