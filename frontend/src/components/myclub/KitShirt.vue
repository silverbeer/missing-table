<template>
  <!-- Decorative: the number is always in the text beside it too. -->
  <svg viewBox="0 0 150 142" class="kit-shirt" aria-hidden="true">
    <path
      d="M53 22L22 38L10 70L33 79L40 66V142H110V66L117 79L140 70L128 38L97 22C92 34 58 34 53 22Z"
      :fill="kit.base"
    />
    <path
      d="M53 22C58 34 92 34 97 22L91 19C86 27 64 27 59 19ZM10 70L33 79L35 74L12 65ZM140 70L117 79L115 74L138 65Z"
      :fill="kit.trim"
    />
    <text
      v-if="number != null"
      x="75"
      y="102"
      text-anchor="middle"
      font-size="46"
      font-weight="900"
      :fill="kit.ink"
    >
      {{ number }}
    </text>
  </svg>
</template>

<script setup>
defineProps({
  // `{ base, trim, ink }` (utils/clubKit.js)
  kit: { type: Object, required: true },
  number: { type: [Number, String], default: null },
});
</script>

<style scoped>
.kit-shirt {
  display: block;
  width: 100%;
}
</style>
