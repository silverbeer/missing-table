<template>
  <figure class="pitch" data-testid="squad-pitch">
    <div class="pitch-grass">
      <svg viewBox="0 0 100 120" class="pitch-lines" aria-hidden="true">
        <rect x="3" y="3" width="94" height="114" />
        <path d="M3 60H97" />
        <circle cx="50" cy="60" r="12" />
        <rect x="27" y="3" width="46" height="17" />
        <rect x="27" y="100" width="46" height="17" />
      </svg>
      <ul>
        <li
          v-for="slot in slots"
          :key="slot.position"
          :style="{ left: `${slot.x}%`, top: `${slot.y}%` }"
          data-testid="pitch-slot"
        >
          <template v-if="slot.player">
            <KitShirt
              :kit="kit"
              :number="slot.player.number"
              class="pitch-shirt"
            />
            <strong>{{ nameOf(slot.player) }}</strong>
            <span>{{ startsLabel(slot.starts) }}</span>
          </template>
          <template v-else>
            <span class="pitch-empty">{{ slot.position }}</span>
            <span>Nobody yet</span>
          </template>
        </li>
      </ul>
    </div>
    <figcaption>
      {{ formation }}. The player with the most starts in each position, from
      {{ matches === 1 ? '1 saved lineup' : `${matches} saved lineups` }} this
      season.
    </figcaption>
  </figure>
</template>

<script setup>
import KitShirt from './KitShirt.vue';

defineProps({
  // utils/myClub.js `pitchSlots`
  slots: { type: Array, required: true },
  formation: { type: String, required: true },
  matches: { type: Number, required: true },
  kit: { type: Object, required: true },
});

const nameOf = player =>
  player.name || (player.number != null ? `#${player.number}` : 'Player');
const startsLabel = n => (n === 1 ? '1 start' : `${n} starts`);
</script>

<style scoped>
.pitch {
  max-width: 640px;
  margin: 0 auto 28px;
}

.pitch-grass {
  position: relative;
  aspect-ratio: 100 / 120;
  border-radius: 16px;
  background: rgb(var(--color-pitch));
  color: white;
}

.pitch-lines {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  fill: none;
  stroke: currentColor;
  stroke-width: 0.4;
  opacity: 0.35;
}

.pitch ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.pitch li {
  position: absolute;
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 20%;
  transform: translate(-50%, -50%);
  text-align: center;
  font-size: 12px;
  line-height: 1.25;
}

.pitch li strong {
  max-width: 100%;
  font-size: 13px;
  font-weight: 800;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pitch-shirt {
  width: 62%;
  filter: drop-shadow(0 1px 2px rgba(0, 0, 0, 0.45));
}

.pitch-empty {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 1px dashed currentColor;
  border-radius: 999px;
  font-weight: 700;
}

figcaption {
  margin-top: 10px;
  font-size: 14px;
  color: rgb(var(--color-fg-muted));
}

@media (max-width: 480px) {
  .pitch li {
    font-size: 11px;
  }

  .pitch li strong {
    font-size: 12px;
  }
}
</style>
