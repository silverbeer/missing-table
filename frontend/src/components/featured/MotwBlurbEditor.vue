<template>
  <div class="flex flex-col gap-2" data-testid="motw-blurb-editor">
    <label
      class="text-xs font-bold uppercase tracking-widest text-fg-muted"
      :for="id"
    >
      Why is this the match of the week?
    </label>
    <textarea
      :id="id"
      ref="input"
      v-model="draft"
      class="w-full resize-y rounded-lg border border-line bg-surface-alt px-3 py-2.5 text-[15px] leading-[22px] text-fg focus:border-brand-400 focus:ring-brand-400"
      data-testid="motw-blurb-input"
      rows="2"
      :maxlength="BLURB_MAX"
      placeholder="Two unbeaten records, and only one of them leaves with it."
      @keydown.esc.stop="$emit('cancel')"
      @keydown.enter.meta.prevent="commit"
      @keydown.enter.ctrl.prevent="commit"
    ></textarea>
    <div class="flex items-center gap-2.5">
      <!-- Only speaks up near the limit. -->
      <span
        :class="[
          'flex-1 text-xs tabular-nums',
          remaining <= 40 ? 'font-semibold text-warning' : 'text-fg-muted',
        ]"
        data-testid="motw-blurb-count"
      >
        {{ remaining }} left
      </span>
      <AppButton data-testid="motw-blurb-cancel" @click="$emit('cancel')"
        >Cancel</AppButton
      >
      <AppButton
        variant="primary"
        data-testid="motw-blurb-save"
        :disabled="saving"
        @click="commit"
      >
        {{ saving ? 'Saving…' : 'Save line' }}
      </AppButton>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, useId } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';

// Matches the API's own cap (MotwPick.blurb), so the textarea stops where
// the server would have rejected rather than after it.
const BLURB_MAX = 280;

const props = defineProps({
  blurb: { type: String, default: null },
  saving: { type: Boolean, default: false },
});
const emit = defineEmits(['save', 'cancel']);

const id = `motw-blurb-${useId()}`;
const input = ref(null);
const draft = ref(props.blurb || '');
const remaining = computed(() => BLURB_MAX - draft.value.length);

// Empty means "no line", not "a line that is empty": the share card draws its
// panel when there is one.
const commit = () => emit('save', draft.value.trim() || null);

onMounted(() => input.value?.focus());
</script>
