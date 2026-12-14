<template>
  <svg
    :width="kind === 'second_yellow' ? 15 : 10"
    height="14"
    :viewBox="kind === 'second_yellow' ? '0 0 36 24' : '0 0 24 24'"
    class="inline-block align-middle mx-0.5"
    role="img"
    :aria-label="label"
    :data-testid="`card-icon-${kind}`"
  >
    <!-- A booking (SB-2135): yellow, red, or a second yellow drawn as a
         yellow card overlapping a red one. -->
    <title>{{ label }}</title>
    <template v-if="kind === 'second_yellow'">
      <rect x="14" width="16" height="24" rx="2" fill="#EA3323" />
      <rect x="4" y="0" width="16" height="22" rx="2" fill="#FBBF24" />
    </template>
    <rect
      v-else
      x="4"
      width="16"
      height="24"
      rx="2"
      :fill="kind === 'red' ? '#EA3323' : '#FBBF24'"
    />
  </svg>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  kind: {
    type: String,
    required: true,
    validator: v => ['yellow', 'second_yellow', 'red'].includes(v),
  },
});

const label = computed(
  () =>
    ({
      yellow: 'Yellow card',
      second_yellow: 'Second yellow, sent off',
      red: 'Red card',
    })[props.kind]
);
</script>
