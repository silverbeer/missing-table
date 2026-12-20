<template>
  <div class="flex flex-col items-center gap-3">
    <div class="flex w-full items-center gap-2">
      <button
        v-if="photos.length > 1"
        type="button"
        aria-label="Previous photo"
        :class="ARROW"
        @click="step(-1)"
      >
        ‹
      </button>
      <div class="flex min-h-[250px] flex-1 items-center justify-center">
        <img
          :src="photos[index]"
          alt="Player photo"
          class="max-h-[300px] max-w-full rounded-xl object-contain shadow-md"
        />
      </div>
      <button
        v-if="photos.length > 1"
        type="button"
        aria-label="Next photo"
        :class="ARROW"
        @click="step(1)"
      >
        ›
      </button>
    </div>
    <div v-if="photos.length > 1" class="flex">
      <button
        v-for="(photo, i) in photos"
        :key="photo"
        type="button"
        class="p-2"
        :aria-label="`Photo ${i + 1}`"
        :aria-current="i === index"
        @click="picked = i"
      >
        <span
          :class="[
            'block h-2.5 w-2.5 rounded-full',
            i === index
              ? 'scale-125 bg-(--club-fill,rgb(var(--color-fg))) ring-1 ring-(--club-trim,rgb(var(--color-fg)))'
              : 'bg-line',
          ]"
        />
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';

/** A player's photos, one at a time. */
const props = defineProps({
  photos: { type: Array, required: true }, // at least one URL
});

const ARROW =
  'flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-surface-alt text-2xl text-fg hover:bg-line';

const picked = ref(0);
// A photo can be deleted while it is showing.
const index = computed(() => Math.min(picked.value, props.photos.length - 1));
const step = by => {
  const { length } = props.photos;
  picked.value = (index.value + by + length) % length;
};
</script>
