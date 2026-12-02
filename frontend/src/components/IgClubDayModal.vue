<template>
  <!--
    Club Day share (SB-1953): one club's day at a tournament as a 4:5
    Instagram post (1080×1350). The card is the Team Schedule card
    (IgFestSchedule, SB-1917) given the club's day, so it previews before a
    ball is kicked, runs a record mid-day and recaps once every match is in.
  -->
  <div
    v-if="open"
    class="fixed inset-0 z-[1020] flex items-center justify-center bg-black/60 p-3"
    data-testid="club-day-share-modal"
    @click.self="$emit('close')"
  >
    <div
      class="w-full max-w-md max-h-full overflow-y-auto rounded-xl bg-card text-fg shadow-xl p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Share this club's day"
    >
      <header class="flex items-center justify-between mb-3">
        <h2 class="text-base font-bold">Share to Instagram</h2>
        <button
          type="button"
          class="w-9 h-9 rounded-full hover:bg-surface-alt"
          aria-label="Close"
          data-testid="club-day-share-close"
          @click="$emit('close')"
        >
          ×
        </button>
      </header>

      <div class="cd-preview mx-auto">
        <div class="cd-scaler">
          <IgFestSchedule
            :schedule="schedule"
            format="post"
            data-testid="club-day-preview-card"
          />
        </div>
      </div>

      <p
        v-if="error"
        class="mt-2 text-sm text-red-600"
        data-testid="club-day-share-error"
      >
        {{ error }}
      </p>

      <button
        type="button"
        class="mt-3 w-full h-11 rounded-lg bg-brand-600 text-white font-semibold disabled:opacity-60"
        :disabled="busy"
        data-testid="club-day-share-save"
        @click="onSave"
      >
        <span v-if="busy">Generating…</span>
        <span v-else-if="prepared">Ready — tap to save</span>
        <span v-else-if="useShareSheet">Save image</span>
        <span v-else>Download PNG</span>
      </button>
      <p class="mt-2 text-xs text-fg-muted">
        1080×1350, Instagram's portrait post size.
      </p>
    </div>

    <!-- Full-size copy for html2canvas, offscreen. -->
    <div class="cd-capture-host" aria-hidden="true">
      <IgFestSchedule ref="captureCard" :schedule="schedule" format="post" />
    </div>
  </div>
</template>

<script setup>
import { ref, shallowRef, watch } from 'vue';
import html2canvas from 'html2canvas';
import IgFestSchedule from './ig/IgFestSchedule.vue';
import { withHtml2canvasBaselineFix } from '../utils/igCapture';
import { downloadBlob, prefersShareSheet, shareFile } from '../utils/saveImage';

const props = defineProps({
  open: { type: Boolean, default: false },
  // clubDaySchedule(...) from utils/clubDay.
  schedule: { type: Object, required: true },
  fileName: { type: String, default: 'club-day.png' },
});
defineEmits(['close']);

const captureCard = ref(null);
const busy = ref(false);
const error = ref('');
const useShareSheet = prefersShareSheet();
// Safari refuses a share that outlasts the tap; the drawn card waits for a
// second tap (as in IgShareModal, SB-1923).
const prepared = shallowRef(null);

watch(
  () => props.schedule,
  () => {
    prepared.value = null;
  }
);

const capture = async () => {
  const el = captureCard.value?.root;
  if (!el) throw new Error('Capture card not mounted');
  if (document.fonts) {
    try {
      await document.fonts.load('400 116px Anton');
      await document.fonts.load('italic 900 74px "Barlow Condensed"');
      await document.fonts.ready;
    } catch {
      // A font that fails to load still leaves a card.
    }
  }
  const canvas = await withHtml2canvasBaselineFix(() =>
    html2canvas(el, {
      backgroundColor: '#0b0b0d',
      scale: 1,
      useCORS: true,
      allowTaint: false,
      logging: false,
      width: 1080,
      height: 1350,
      windowWidth: 1080,
      windowHeight: 1350,
    })
  );
  return new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
};

const share = async file => {
  const outcome = await shareFile(file);
  prepared.value = outcome === 'needs-tap' ? file : null;
};

const onSave = async () => {
  if (busy.value) return;
  error.value = '';
  if (prepared.value) {
    try {
      await share(prepared.value);
    } catch {
      prepared.value = null;
      error.value = "Couldn't open sharing. Try again.";
    }
    return;
  }
  busy.value = true;
  try {
    const blob = await capture();
    if (useShareSheet) {
      const file = new File([blob], props.fileName, { type: 'image/png' });
      try {
        await share(file);
      } catch {
        downloadBlob(blob, props.fileName);
      }
    } else {
      downloadBlob(blob, props.fileName);
    }
  } catch (err) {
    console.error('Failed to generate club day card:', err);
    error.value = 'Failed to generate the card. Try again.';
  } finally {
    busy.value = false;
  }
};
</script>

<style scoped>
/* 1080×1350 shown at 300px wide: fits a 360px phone inside the panel. */
.cd-preview {
  width: 300px;
  max-width: 100%;
  aspect-ratio: 1080 / 1350;
  overflow: hidden;
  border-radius: 8px;
}
.cd-scaler {
  width: 1080px;
  height: 1350px;
  transform: scale(0.27778);
  transform-origin: top left;
}
.cd-capture-host {
  position: fixed;
  left: -20000px;
  top: 0;
  width: 1080px;
  height: 1350px;
  pointer-events: none;
}
</style>
