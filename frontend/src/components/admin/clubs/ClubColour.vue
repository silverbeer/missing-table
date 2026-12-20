<template>
  <AppField :label="label" :for="id">
    <div class="flex items-center gap-2">
      <input
        v-model="colour"
        type="color"
        :aria-label="`Choose ${label.toLowerCase()}`"
        class="h-11 w-12 shrink-0 cursor-pointer rounded-lg border border-line bg-card p-1"
      />
      <AppInput :id="id" v-model="colour" maxlength="7" />
    </div>
  </AppField>
</template>

<script setup>
import { useId } from 'vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';

/** One of a club's colours: pick it, or type its hex code. */
defineProps({ label: { type: String, required: true } });
const colour = defineModel({ type: String, default: '' });
const id = useId();
</script>
