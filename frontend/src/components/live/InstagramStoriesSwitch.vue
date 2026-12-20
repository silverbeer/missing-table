<template>
  <div
    class="space-y-1 border-b border-line px-4 py-2"
    data-testid="instagram-stories-switch"
  >
    <AppCheck
      :model-value="shown"
      :disabled="busy"
      data-testid="instagram-stories-input"
      @update:model-value="change"
    >
      <strong>Post Instagram Stories</strong>
    </AppCheck>
    <p class="text-xs text-fg-muted">
      Kickoff, goals and half-time post to @getmissingtable. Fest matches only.
    </p>
    <AppNotice v-if="error">{{ error }}</AppNotice>
  </div>
</template>

<script setup>
// SB-2021: the scorer's per-match switch for live Instagram Stories (SB-2018).
// Off by default; shown only to a scorer the API marks as available.
import { ref, watch } from 'vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppNotice from '@/components/ui/AppNotice.vue';

const props = defineProps({
  enabled: { type: Boolean, default: false },
  setEnabled: { type: Function, required: true },
});

// What the switch shows: flips at once, and back if the server refuses.
const shown = ref(props.enabled);
watch(
  () => props.enabled,
  value => {
    shown.value = value;
  }
);
const busy = ref(false);
const error = ref('');

async function change(wanted) {
  shown.value = wanted;
  busy.value = true;
  error.value = '';
  const result = await props.setEnabled(wanted);
  busy.value = false;
  if (!result?.success) {
    shown.value = props.enabled;
    error.value = 'Could not change Instagram Stories. Try again.';
  }
}
</script>
