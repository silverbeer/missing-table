<template>
  <!-- Admin editor for the "Why" list (SB-1577). The parent owns the save. -->
  <div
    class="flex max-w-[62ch] flex-col gap-2"
    data-testid="motw-reasons-editor"
  >
    <span class="text-xs font-bold uppercase tracking-wider text-fg-muted"
      >Why this is the Match of the Week</span
    >
    <ol class="flex flex-col gap-1.5">
      <li
        v-for="(row, i) in rows"
        :key="row.key"
        class="flex items-center gap-1.5 max-[481px]:flex-wrap"
        data-testid="motw-reason-row"
      >
        <AppSelect
          v-model="row.kind"
          class="max-w-38 shrink-0"
          :aria-label="`Reason ${i + 1} kind`"
          data-testid="motw-reason-kind"
        >
          <option value="">—</option>
          <option v-for="k in REASON_KINDS" :key="k.value" :value="k.value">
            {{ k.icon }} {{ k.label }}
          </option>
        </AppSelect>
        <input
          v-model="row.text"
          class="min-h-[44px] min-w-0 flex-1 rounded-lg border-line bg-card px-2 text-sm text-fg focus:border-brand-400 focus:ring-brand-400 max-[481px]:order-first max-[481px]:basis-full"
          type="text"
          :maxlength="REASON_TEXT_MAX"
          :aria-label="`Reason ${i + 1}`"
          placeholder="1st vs 3rd, two points apart"
          data-testid="motw-reason-input"
          @keydown.esc.stop="$emit('cancel')"
        />
        <AppButton
          class="w-11 shrink-0"
          :disabled="i === 0"
          :aria-label="`Move reason ${i + 1} up`"
          data-testid="motw-reason-up"
          @click="move(i, -1)"
        >
          ↑
        </AppButton>
        <AppButton
          class="w-11 shrink-0"
          :disabled="i === rows.length - 1"
          :aria-label="`Move reason ${i + 1} down`"
          data-testid="motw-reason-down"
          @click="move(i, 1)"
        >
          ↓
        </AppButton>
        <AppButton
          class="w-11 shrink-0"
          :aria-label="`Remove reason ${i + 1}`"
          data-testid="motw-reason-remove"
          @click="remove(i)"
        >
          ✕
        </AppButton>
      </li>
    </ol>
    <div class="flex flex-wrap items-center gap-2.5">
      <AppButton
        variant="quiet"
        :disabled="rows.length >= REASONS_MAX"
        data-testid="motw-reason-add"
        @click="add"
      >
        + Add reason
      </AppButton>
      <span
        class="mr-auto text-xs text-fg-muted"
        data-testid="motw-reasons-count"
        >{{ rows.length }}/{{ REASONS_MAX }}</span
      >
      <AppButton data-testid="motw-reasons-cancel" @click="$emit('cancel')">
        Cancel
      </AppButton>
      <AppButton
        variant="primary"
        data-testid="motw-reasons-save"
        :disabled="saving"
        @click="$emit('save', cleanReasons(rows))"
      >
        {{ saving ? 'Saving…' : 'Save reasons' }}
      </AppButton>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue';
import AppButton from './ui/AppButton.vue';
import AppSelect from './ui/AppSelect.vue';
import {
  REASON_KINDS,
  REASON_TEXT_MAX,
  REASONS_MAX,
  cleanReasons,
} from '@/utils/featuredReasons';

const props = defineProps({
  reasons: { type: Array, default: null },
  saving: { type: Boolean, default: false },
});
defineEmits(['save', 'cancel']);

let seq = 0;
const toRow = r => ({ key: ++seq, text: r?.text ?? '', kind: r?.kind ?? '' });

// Opening with nothing written gives one blank row to type into.
const rows = ref(
  props.reasons && props.reasons.length
    ? props.reasons.map(toRow)
    : [toRow(null)]
);

const add = () => {
  if (rows.value.length < REASONS_MAX) rows.value.push(toRow(null));
};
const remove = i => rows.value.splice(i, 1);
const move = (i, delta) => {
  const j = i + delta;
  if (j < 0 || j >= rows.value.length) return;
  const next = rows.value.slice();
  [next[i], next[j]] = [next[j], next[i]];
  rows.value = next;
};
</script>
