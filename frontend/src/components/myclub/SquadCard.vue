<template>
  <article
    class="squad-card"
    :class="{ 'squad-card--you': isYou, 'squad-card--flipped': flipped }"
    data-testid="squad-card"
  >
    <!-- Under both sides, so it keeps the focus when the card turns. -->
    <button
      type="button"
      class="squad-flip"
      :aria-pressed="flipped"
      :aria-label="`${name}: season stats`"
      data-testid="squad-flip"
      @click="flip"
    />
    <div class="squad-sides">
      <div
        class="squad-side"
        :style="side"
        :inert="flipped || undefined"
        data-testid="squad-front"
      >
        <div class="squad-picture">
          <template v-if="photoUrl">
            <img :src="photoUrl" alt="" class="squad-photo" loading="lazy" />
            <span
              v-if="player.number != null"
              class="squad-number"
              :style="{ background: kit.base, color: kit.ink }"
              >{{ player.number }}</span
            >
          </template>
          <KitShirt
            v-else
            :kit="kit"
            :number="player.number"
            class="squad-shirt"
          />
        </div>

        <div class="squad-text">
          <h4 class="squad-name">
            {{ name }}
            <span v-if="isYou" class="squad-you">You</span>
          </h4>
          <p v-if="player.positions.length" class="squad-positions">
            {{ player.positions.join(', ') }}
          </p>
          <div v-if="links.length" class="squad-links">
            <a
              v-for="link in links"
              :key="link.name"
              :href="link.href"
              target="_blank"
              rel="noopener noreferrer"
              class="squad-link"
              :aria-label="`${name} on ${link.name}`"
            >
              <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <path :d="link.icon" />
              </svg>
            </a>
          </div>
        </div>
        <svg class="squad-turn" viewBox="0 0 20 20" aria-hidden="true">
          <path
            d="M4 10a6 6 0 0 1 10.5-4M16 10a6 6 0 0 1-10.5 4M15 2.5V6h-3.5M5 17.5V14h3.5"
          />
        </svg>
      </div>

      <div
        class="squad-side squad-back"
        :style="side"
        :inert="!flipped || undefined"
        aria-live="polite"
        data-testid="squad-back"
      >
        <template v-if="flipped || turned">
          <p class="squad-back-name">{{ name }}</p>
          <dl v-if="stats" class="squad-stats">
            <div v-for="s in stats" :key="s.label">
              <dd>{{ s.value ?? '—' }}</dd>
              <dt>{{ s.label }}</dt>
            </div>
          </dl>
          <p v-else class="squad-note">{{ note }}</p>
          <p v-if="stats" class="squad-scope">This season, all matches</p>
          <!-- Only a player with an account has a page to open. -->
          <button
            v-if="player.user_id"
            type="button"
            class="squad-open"
            data-testid="squad-open"
            @click="$emit('open', player.user_id)"
          >
            Profile
          </button>
        </template>
      </div>
    </div>
  </article>
</template>

<script setup>
import { computed, ref } from 'vue';
import { cardStats } from '@/utils/myClub';
import KitShirt from './KitShirt.vue';
import { SOCIAL_ICONS } from './socialIcons';

const props = defineProps({
  // One entry of GET /api/teams/{id}/squad
  player: { type: Object, required: true },
  kit: { type: Object, required: true },
  isYou: { type: Boolean, default: false },
  // The team's season stats rows: undefined while loading, null when they
  // could not be loaded. Asked for with `need-stats` on the first turn.
  season: { type: Array, default: undefined },
});
const emit = defineEmits(['open', 'need-stats']);

const flipped = ref(false);
// Stays true, so the back does not empty while it turns away.
const turned = ref(false);
const flip = () => {
  flipped.value = !flipped.value;
  turned.value = true;
  if (flipped.value) emit('need-stats');
};

const side = computed(() =>
  props.isYou ? { borderColor: props.kit.trim } : null
);
const stats = computed(() => cardStats(props.season, props.player.player_id));
const note = computed(() => {
  if (props.season === undefined) return 'Loading...';
  if (props.season === null) return "Stats couldn't load.";
  return 'No stats recorded yet this season.';
});

const name = computed(
  () =>
    props.player.name ||
    (props.player.number != null ? `#${props.player.number}` : 'Player')
);

const photoUrl = computed(
  () =>
    props.player[`photo_${props.player.profile_photo_slot || 1}_url`] || null
);

const links = computed(() =>
  [
    ['Instagram', 'instagram_handle', 'https://instagram.com/'],
    ['Snapchat', 'snapchat_handle', 'https://snapchat.com/add/'],
    ['TikTok', 'tiktok_handle', 'https://tiktok.com/@'],
  ]
    .filter(([, field]) => props.player[field])
    .map(([label, field, base]) => ({
      name: label,
      href: base + encodeURIComponent(props.player[field]),
      icon: SOCIAL_ICONS[label],
    }))
);
</script>

<style scoped>
.squad-card {
  position: relative;
  perspective: 900px;
}

.squad-flip {
  position: absolute;
  inset: 0;
  width: 100%;
  border: 0;
  border-radius: 16px;
  background: none;
  cursor: pointer;
}

.squad-flip:focus-visible {
  outline: none;
}

.squad-flip:focus-visible + .squad-sides {
  border-radius: 16px;
  outline: 3px solid theme('colors.brand.400');
  outline-offset: 2px;
}

/* Both sides share one cell, so the card keeps its size when it turns. Clicks
   fall through to .squad-flip except on the links. */
.squad-sides {
  position: relative;
  display: grid;
  height: 100%;
  pointer-events: none;
  transform-style: preserve-3d;
  transition: transform 0.45s ease;
}

.squad-card--flipped .squad-sides {
  transform: rotateY(180deg);
}

.squad-side {
  position: relative;
  grid-area: 1 / 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
  border: 2px solid rgb(var(--color-line));
  border-radius: 16px;
  background: rgb(var(--color-card));
  backface-visibility: hidden;
  transition: border-color 0.15s ease;
}

.squad-card--you .squad-side {
  border-width: 3px;
}

.squad-flip:hover + .squad-sides .squad-side {
  border-color: rgb(var(--color-fg-muted));
}

.squad-back {
  transform: rotateY(180deg);
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 10px;
  text-align: center;
}

.squad-back-name {
  margin: 0;
  max-width: 100%;
  font-size: 15px;
  font-weight: 800;
  color: rgb(var(--color-fg));
  overflow-wrap: anywhere;
}

.squad-stats {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  width: 100%;
  margin: 0;
}

.squad-stats dd {
  margin: 0;
  font-size: 24px;
  font-weight: 900;
  line-height: 1.1;
  color: rgb(var(--color-fg));
}

.squad-stats dt,
.squad-scope,
.squad-note {
  margin: 0;
  font-size: 12px;
  color: rgb(var(--color-fg-muted));
}

.squad-note {
  font-size: 14px;
}

.squad-open {
  min-height: 40px;
  padding: 0 16px;
  border: 1px solid rgb(var(--color-line));
  border-radius: 999px;
  background: none;
  font-size: 14px;
  font-weight: 700;
  color: rgb(var(--color-fg));
  cursor: pointer;
  pointer-events: auto;
}

.squad-open:hover {
  border-color: rgb(var(--color-fg-muted));
}

.squad-turn {
  position: absolute;
  right: 10px;
  bottom: 10px;
  width: 16px;
  height: 16px;
  fill: none;
  stroke: rgb(var(--color-fg-muted));
  stroke-width: 1.5;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.squad-picture {
  position: relative;
  aspect-ratio: 150 / 142;
  overflow: hidden;
  /* Light in both themes, so a dark shirt always stands out. */
  background: #e8ecf6;
}

.squad-shirt {
  height: 100%;
}

.squad-photo {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: top;
}

.squad-number {
  position: absolute;
  top: 8px;
  right: 8px;
  min-width: 36px;
  padding: 6px;
  border-radius: 999px;
  text-align: center;
  font-size: 15px;
  font-weight: 800;
  line-height: 24px;
}

.squad-text {
  padding: 10px 12px 12px;
}

.squad-name {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: 16px;
  font-weight: 800;
  color: rgb(var(--color-fg));
  overflow-wrap: anywhere;
}

.squad-you {
  padding: 1px 8px;
  border-radius: 999px;
  background: rgb(var(--color-fg));
  color: rgb(var(--color-card));
  font-size: 12px;
  font-weight: 700;
}

.squad-positions {
  margin: 2px 0 0;
  font-size: 13px;
  font-weight: 600;
  color: rgb(var(--color-fg-muted));
}

.squad-links {
  position: relative;
  z-index: 1;
  display: flex;
  gap: 4px;
  width: fit-content;
  margin: 6px 0 -6px -10px;
}

.squad-link {
  pointer-events: auto;
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  color: rgb(var(--color-fg-muted));
}

.squad-link:hover {
  color: rgb(var(--color-fg));
}

.squad-link svg {
  width: 20px;
  height: 20px;
}

@media (prefers-reduced-motion: reduce) {
  .squad-sides {
    transition: none;
  }
}
</style>
