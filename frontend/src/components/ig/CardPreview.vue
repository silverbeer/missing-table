<template>
  <div
    ref="frame"
    class="relative mx-auto w-full overflow-hidden rounded-lg"
    :style="{ maxWidth: `${maxWidth}px`, aspectRatio: `1080 / ${height}` }"
    data-testid="card-preview"
  >
    <div
      class="absolute left-0 top-0 w-[1080px] origin-top-left"
      :style="{ height: `${height}px`, transform: `scale(${scale})` }"
    >
      <slot />
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue';

/**
 * A 1080-wide Instagram card, scaled to the width there is (SB-2255), so a
 * phone shows the whole card rather than its left half.
 */
const props = defineProps({
  height: { type: Number, required: true },
  maxWidth: { type: Number, default: 300 },
});

const frame = ref(null);
const scale = ref(props.maxWidth / 1080);
let observer = null;

onMounted(() => {
  if (typeof ResizeObserver === 'undefined') return;
  observer = new ResizeObserver(([entry]) => {
    if (entry.contentRect.width) scale.value = entry.contentRect.width / 1080;
  });
  observer.observe(frame.value);
});
onBeforeUnmount(() => observer?.disconnect());
</script>
