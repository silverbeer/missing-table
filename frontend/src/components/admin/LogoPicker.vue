<template>
  <div>
    <p class="mb-1 text-sm font-semibold text-fg">{{ label }}</p>
    <div class="flex items-center gap-4">
      <img
        v-if="preview || url"
        :src="preview || url"
        :alt="`${label} preview`"
        class="h-16 w-16 rounded-lg border border-line bg-surface-alt object-contain"
      />
      <div
        v-else
        class="flex h-16 w-16 items-center justify-center rounded-lg border-2 border-dashed border-line text-xs text-fg-muted"
      >
        None
      </div>
      <div>
        <input
          ref="input"
          type="file"
          accept="image/png,image/jpeg,image/jpg"
          class="hidden"
          :aria-label="label"
          data-testid="logo-file"
          @change="choose"
        />
        <AppButton :disabled="disabled" @click="input.click()"
          >Choose Image</AppButton
        >
        <p class="mt-1 text-xs text-fg-muted">{{ hint }}</p>
      </div>
    </div>
    <AppNotice v-if="problem" class="mt-2">{{ problem }}</AppNotice>
  </div>
</template>

<script setup>
import { ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import { logoProblem } from '@/utils/imageFile';

/** Choose a logo and see it (SB-2253). `v-model` is the file, sent on save. */
defineProps({
  label: { type: String, required: true },
  // The logo there is now.
  url: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
  hint: { type: String, default: 'PNG or JPG, max 2MB' },
});
const file = defineModel({ type: Object, default: null });

const input = ref(null);
const preview = ref('');
const problem = ref('');

const choose = event => {
  const chosen = event.target.files[0];
  event.target.value = ''; // so the same file can be chosen again
  if (!chosen) return;
  problem.value = logoProblem(chosen) || '';
  if (problem.value) return;
  file.value = chosen;
  // A data: address; the live site's content policy blocks blob: pictures.
  const reader = new FileReader();
  reader.onload = () => (preview.value = reader.result);
  reader.readAsDataURL(chosen);
};
</script>
