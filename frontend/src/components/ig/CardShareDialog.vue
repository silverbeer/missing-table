<template>
  <AppDialog
    title="Share to Instagram"
    max-width="max-w-md"
    :data-testid="`${id}-share-modal`"
    @close="$emit('close')"
  >
    <p
      v-if="subject"
      class="text-sm text-fg-muted"
      :data-testid="`${id}-share-subject`"
    >
      {{ subject }}
    </p>

    <AppSegmented v-model="chosen" label="Card design" :options="options" />

    <CardPreview :height="design.height">
      <component
        :is="design.component"
        v-bind="cardProps"
        :format="design.format"
        :data-testid="`${id}-preview-card`"
      />
    </CardPreview>

    <AppNotice v-if="error" :data-testid="`${id}-share-error`">
      {{ error }}
    </AppNotice>

    <CardImageButtons
      :id="`${id}-share`"
      :copy-text="copyText"
      :save-text="saveText"
      :disabled="busy"
      @copy="copy"
      @save="save"
    />

    <!-- An admin's Post for the card shown above. -->
    <slot :design="design" />

    <p class="text-xs text-fg-muted">{{ HINTS[design.format] }}</p>
  </AppDialog>

  <!-- Full-size copy for html2canvas, offscreen. -->
  <div
    class="card-capture"
    :style="{ height: `${design.height}px` }"
    aria-hidden="true"
  >
    <component
      :is="design.component"
      ref="captureCard"
      v-bind="cardProps"
      :format="design.format"
    />
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import { useCardImage } from '@/composables/useCardImage';
import AppDialog from '../ui/AppDialog.vue';
import AppNotice from '../ui/AppNotice.vue';
import AppSegmented from '../ui/AppSegmented.vue';
import CardImageButtons from './CardImageButtons.vue';
import CardPreview from './CardPreview.vue';

/**
 * One card in a few designs, to copy or download (SB-2255): a club's day, a
 * bracket. The share dialog of a match is IgShareModal, which has far more to
 * choose. Mount it only while it is open.
 */
const props = defineProps({
  // Starts every test id: 'club-day', 'bracket'.
  id: { type: String, required: true },
  subject: { type: String, default: null },
  // [{ key, label, component, background, format: 'post' | 'story' }]
  designs: { type: Array, required: true },
  // What the card shows. Pass a computed: a new object is a new card.
  cardProps: { type: Object, required: true },
  fileName: { type: String, required: true },
});
defineEmits(['close']);

const HEIGHTS = { post: 1350, story: 1920 };
const HINTS = {
  post: "1080×1350, Instagram's portrait post size.",
  story: '1080×1920, Instagram Story size.',
};

const chosen = ref(props.designs[0].key);
const design = computed(() => {
  const d = props.designs.find(x => x.key === chosen.value) || props.designs[0];
  return { ...d, height: HEIGHTS[d.format] };
});
const options = computed(() =>
  props.designs.map(d => ({
    id: d.key,
    label: d.label,
    attrs: { 'data-testid': `${props.id}-design-${d.key}` },
  }))
);

const captureCard = ref(null);
const { busy, error, copyText, saveText, copy, save } = useCardImage({
  element: () => captureCard.value?.root,
  size: () => ({ width: 1080, height: design.value.height }),
  background: () => design.value.background,
  fonts: () => ['400 116px Anton', 'italic 900 74px "Barlow Condensed"'],
  fileName: () =>
    design.value.format === 'story'
      ? props.fileName.replace(/\.png$/, '-story.png')
      : props.fileName,
  drawnFrom: () => [props.cardProps, chosen.value],
});
</script>

<style scoped>
.card-capture {
  position: fixed;
  left: -20000px;
  top: 0;
  width: 1080px;
  pointer-events: none;
}
</style>
