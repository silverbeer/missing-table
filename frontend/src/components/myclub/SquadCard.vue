<template>
  <article
    class="squad-card"
    :class="{ 'squad-card--you': isYou }"
    :style="isYou ? { borderColor: kit.trim } : null"
    data-testid="squad-card"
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
      <KitShirt v-else :kit="kit" :number="player.number" class="squad-shirt" />
    </div>

    <div class="squad-text">
      <h4 class="squad-name">
        <!-- Only a player with an account has a page to open. -->
        <button
          v-if="player.user_id"
          type="button"
          class="squad-open"
          @click="$emit('open', player.user_id)"
        >
          {{ name }}
        </button>
        <template v-else>{{ name }}</template>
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
  </article>
</template>

<script setup>
import { computed } from 'vue';
import KitShirt from './KitShirt.vue';
import { SOCIAL_ICONS } from './socialIcons';

const props = defineProps({
  // One entry of GET /api/teams/{id}/squad
  player: { type: Object, required: true },
  kit: { type: Object, required: true },
  isYou: { type: Boolean, default: false },
});
defineEmits(['open']);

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
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 2px solid rgb(var(--color-line));
  border-radius: 16px;
  background: rgb(var(--color-card));
  transition: transform 0.15s ease;
}

.squad-card--you {
  border-width: 3px;
}

.squad-card:has(.squad-open):hover {
  transform: translateY(-3px);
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

.squad-open {
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
  color: inherit;
  text-align: left;
  cursor: pointer;
}

/* The whole card opens the player; the links above it stay their own. */
.squad-open::after {
  content: '';
  position: absolute;
  inset: 0;
}

.squad-open:focus-visible {
  outline: none;
}

.squad-open:focus-visible::after {
  border-radius: 13px;
  outline: 3px solid #2563eb;
  outline-offset: -3px;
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
  .squad-card {
    transition: none;
  }
}
</style>
