<template>
  <section
    class="mb-6 flex flex-col items-center gap-6 rounded-2xl border-b-8 border-(--club-trim) bg-(--club-fill) p-6 text-center text-(--club-ink) shadow-lg md:flex-row md:items-stretch md:text-left"
    data-testid="profile-hero"
  >
    <img
      v-if="picture"
      :src="picture"
      :alt="pictureAlt || name"
      :class="[
        'shrink-0 rounded-xl',
        photo
          ? 'h-30 w-30 border-3 border-current/30 object-cover md:h-40 md:w-40'
          : 'h-32 w-32 object-contain',
      ]"
    />
    <div
      v-else
      class="flex h-30 w-30 shrink-0 items-center justify-center rounded-xl border-3 border-current/30 bg-current/20 text-5xl font-bold"
      aria-hidden="true"
    >
      {{ initial }}
    </div>

    <div class="flex min-w-0 flex-1 flex-col gap-2">
      <div
        class="flex flex-wrap items-center justify-center gap-3 md:justify-start"
      >
        <h2 class="text-2xl font-bold md:text-3xl">{{ name }}</h2>
        <span
          v-for="badge in badges"
          :key="badge"
          class="rounded-full bg-current/20 px-3 py-1 text-xs font-semibold uppercase tracking-wide"
        >
          {{ badge }}
        </span>
      </div>
      <slot />
      <dl
        v-if="stats.length"
        class="my-2 flex justify-center gap-8 md:justify-start"
      >
        <div
          v-for="stat in stats"
          :key="stat.label"
          class="flex flex-col-reverse text-center"
        >
          <dt class="text-xs uppercase opacity-80">{{ stat.label }}</dt>
          <dd class="text-2xl font-bold" :data-testid="stat.testid">
            {{ stat.value }}
          </dd>
        </div>
      </dl>
      <div
        class="mt-auto flex flex-wrap justify-center gap-3 pt-2 md:justify-start"
      >
        <slot name="actions" />
      </div>
      <div><LiveUpdatesTeaser variant="hero" /></div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import LiveUpdatesTeaser from './LiveUpdatesTeaser.vue';

/**
 * The top of a profile, in the club's colours (SB-2231, SB-2250): a crest or a
 * photo, the name, a few numbers and the buttons (HeroButton).
 */
const props = defineProps({
  name: { type: String, required: true },
  picture: { type: String, default: null },
  pictureAlt: { type: String, default: null },
  // A person, cropped to fill; a crest is shown whole.
  photo: { type: Boolean, default: false },
  // Instead of a picture; the first letter of the name by default.
  placeholder: { type: String, default: null },
  badges: { type: Array, default: () => [] },
  stats: { type: Array, default: () => [] }, // [{ label, value, testid? }]
});

const initial = computed(
  () => props.placeholder || props.name.charAt(0).toUpperCase()
);
</script>
