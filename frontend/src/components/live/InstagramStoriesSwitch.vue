<template>
  <div class="stories-switch" data-testid="instagram-stories-switch">
    <label class="stories-row">
      <span class="stories-label">Post Instagram Stories</span>
      <input
        type="checkbox"
        role="switch"
        class="stories-input"
        data-testid="instagram-stories-input"
        :checked="shown"
        :disabled="busy"
        :aria-checked="shown"
        @change="onChange"
      />
    </label>
    <p class="stories-help">
      Kickoff, goals and half-time post to @getmissingtable. Fest matches only.
    </p>
    <p v-if="error" class="stories-error" role="alert">{{ error }}</p>
  </div>
</template>

<script setup>
// SB-2021: the scorer's per-match switch for live Instagram Stories (SB-2018).
// Off by default; shown only to a scorer the API marks as available.
import { ref, watch } from 'vue';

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

async function onChange(event) {
  const wanted = event.target.checked;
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

<style scoped>
.stories-switch {
  padding: 10px 16px;
  background: #1e1e3f;
  border-bottom: 1px solid #333;
  color: white;
}

.stories-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-weight: 600;
  cursor: pointer;
}

.stories-input {
  width: 22px;
  height: 22px;
  accent-color: #e1306c;
  cursor: pointer;
}

.stories-help {
  margin: 4px 0 0;
  font-size: 12px;
  color: #aaa;
}

.stories-error {
  margin: 4px 0 0;
  font-size: 12px;
  color: #ff6b6b;
}
</style>
