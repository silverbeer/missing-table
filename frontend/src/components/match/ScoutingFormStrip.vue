<template>
  <!--
    A team's "Last N" strip (SB-1869): oldest to newest, latest on the right,
    like the league table's Form column. The API sends `form` newest first.
  -->
  <div
    v-if="results.length"
    class="flex gap-1"
    :class="align === 'end' ? 'justify-end' : ''"
    role="img"
    :aria-label="label"
    data-testid="scouting-form"
  >
    <span
      v-for="f in results"
      :key="f.match_id"
      :title="formChipTitle(f)"
      :class="[
        'w-6 h-6 rounded-sm text-xs font-bold flex items-center justify-center',
        resultClass(f.result),
      ]"
      data-testid="scouting-form-result"
      >{{ f.result }}</span
    >
  </div>
</template>

<script setup>
import { computed } from 'vue';
import {
  formChipTitle,
  formStripLabel,
  oldestFirst,
} from '../../utils/formStrip';

const props = defineProps({
  /** The dossier's `form`, newest first, as the API sends it. */
  form: { type: Array, default: () => [] },
  /** 'start' or 'end': which edge the chips sit on. */
  align: { type: String, default: 'start' },
});

const results = computed(() => oldestFirst(props.form));
const label = computed(() => formStripLabel(results.value.map(f => f.result)));

const resultClass = r => {
  if (r === 'W') return 'bg-green-700 text-white';
  if (r === 'L') return 'bg-red-600 text-white';
  return 'bg-surface-alt text-fg border border-line';
};
</script>
