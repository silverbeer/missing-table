<template>
  <!--
    Club Day share (SB-1953): one club's day at a tournament. Two 4:5 post
    designs (SB-2034): the dusk Team Schedule card (IgFestSchedule, SB-1917)
    and the light Fixtures card (IgClubDayFixtures); and the dusk card as a
    9:16 Story (SB-2085). All preview before a ball is kicked, run a record
    mid-day and recap once every match is in. Copy or download any of them;
    an admin can post the Story straight to Instagram, as with the Match of
    the Day (SB-2082).
  -->
  <div
    v-if="open"
    class="fixed inset-0 z-overlay flex items-center justify-center bg-black/60 p-3"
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

      <div
        class="mb-3 grid grid-cols-3 gap-1 rounded-lg bg-surface-alt p-1"
        role="radiogroup"
        aria-label="Card design"
      >
        <button
          v-for="d in DESIGNS"
          :key="d.key"
          type="button"
          role="radio"
          :aria-checked="design === d.key"
          class="h-9 rounded-md text-sm font-semibold"
          :class="
            design === d.key
              ? 'bg-card text-fg shadow-xs'
              : 'text-fg-muted hover:text-fg'
          "
          :data-testid="`club-day-design-${d.key}`"
          @click="design = d.key"
        >
          {{ d.label }}
        </button>
      </div>

      <div
        class="cd-preview mx-auto"
        :style="{ aspectRatio: `1080 / ${size.height}` }"
      >
        <div class="cd-scaler" :style="{ height: `${size.height}px` }">
          <component
            :is="card"
            :schedule="schedule"
            :format="current.format"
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

      <div class="mt-3 grid grid-cols-2 gap-2">
        <button
          type="button"
          class="h-11 rounded-lg border border-line bg-card text-fg font-semibold disabled:opacity-60"
          :disabled="busy"
          data-testid="club-day-share-copy"
          @click="onCopy"
        >
          <span v-if="copyState === 'copying'">Copying…</span>
          <span v-else-if="copyState === 'copied'">Copied!</span>
          <span v-else>Copy to clipboard</span>
        </button>
        <button
          type="button"
          class="h-11 rounded-lg bg-brand-600 text-white font-semibold disabled:opacity-60"
          :disabled="busy"
          data-testid="club-day-share-save"
          @click="onSave"
        >
          <span v-if="busy && copyState !== 'copying'">Generating…</span>
          <span v-else-if="prepared">Ready — tap to save</span>
          <span v-else-if="useShareSheet">Save image</span>
          <span v-else>Download PNG</span>
        </button>
      </div>

      <!-- SB-2085: an admin posts the Story card shown above (SB-2019's
           day post), from the same modal as Copy and Download. -->
      <ClubDayStoryPost
        v-if="design === 'story' && tournamentId && clubId && date"
        :tournament-id="tournamentId"
        :club-id="clubId"
        :date="date"
      />

      <p class="mt-2 text-xs text-fg-muted">
        {{ current.hint }}
      </p>
    </div>

    <!-- Full-size copy for html2canvas, offscreen. -->
    <div
      class="cd-capture-host"
      :style="{ height: `${size.height}px` }"
      aria-hidden="true"
    >
      <component
        :is="card"
        ref="captureCard"
        :schedule="schedule"
        :format="current.format"
      />
    </div>
  </div>
</template>

<script setup>
import { computed, ref, shallowRef, watch } from 'vue';
import html2canvas from 'html2canvas';
import IgFestSchedule from './ig/IgFestSchedule.vue';
import IgClubDayFixtures from './ig/IgClubDayFixtures.vue';
import ClubDayStoryPost from './ClubDayStoryPost.vue';
import { plainColours, withHtml2canvasBaselineFix } from '../utils/igCapture';
import { downloadBlob, prefersShareSheet, shareFile } from '../utils/saveImage';

const props = defineProps({
  open: { type: Boolean, default: false },
  // clubDaySchedule(...) from utils/clubDay.
  schedule: { type: Object, required: true },
  fileName: { type: String, default: 'club-day.png' },
  // For posting the Story (SB-2085); without them there is no Post button.
  tournamentId: { type: Number, default: null },
  clubId: { type: Number, default: null },
  date: { type: String, default: null },
});
defineEmits(['close']);

const POST_HINT = "1080×1350, Instagram's portrait post size.";
// SB-2034: the two post designs a club's day can be shared as; SB-2085:
// and the dusk card as a Story, which is what the club-day-story template
// draws and so what an admin's Post sends.
const DESIGNS = [
  {
    key: 'dusk',
    label: 'Fest dusk',
    component: IgFestSchedule,
    bg: '#1c1226',
    format: 'post',
    height: 1350,
    hint: POST_HINT,
  },
  {
    key: 'fixtures',
    label: 'Fixtures',
    component: IgClubDayFixtures,
    bg: '#f7f3ea',
    format: 'post',
    height: 1350,
    hint: POST_HINT,
  },
  {
    key: 'story',
    label: 'Story',
    component: IgFestSchedule,
    bg: '#1c1226',
    format: 'story',
    height: 1920,
    hint: '1080×1920, Instagram Story size.',
  },
];
const design = ref('dusk');
const current = computed(
  () => DESIGNS.find(d => d.key === design.value) || DESIGNS[0]
);
const card = computed(() => current.value.component);
const size = computed(() => ({ width: 1080, height: current.value.height }));
const outName = computed(() =>
  current.value.format === 'story'
    ? props.fileName.replace(/\.png$/, '-story.png')
    : props.fileName
);

const captureCard = ref(null);
const busy = ref(false);
const error = ref('');
const useShareSheet = prefersShareSheet();
// Safari refuses a share that outlasts the tap; the drawn card waits for a
// second tap (as in IgShareModal, SB-1923).
const prepared = shallowRef(null);

watch(
  () => [props.schedule, design.value],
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
      backgroundColor: current.value.bg,
      scale: 1,
      useCORS: true,
      allowTaint: false,
      logging: false,
      width: 1080,
      height: size.value.height,
      windowWidth: 1080,
      windowHeight: size.value.height,
      onclone: (_doc, clonedEl) => plainColours(clonedEl),
    })
  );
  return new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
};

const copyState = ref(null); // 'copying' | 'copied'
const onCopy = async () => {
  if (busy.value) return;
  error.value = '';
  busy.value = true;
  copyState.value = 'copying';
  try {
    // write() runs inside the tap with the PNG still to come: Safari refuses
    // a write made after the card has been drawn (SB-1923).
    const png = capture();
    // If the write itself is refused, the drawing is never awaited.
    png.catch(() => {});
    await navigator.clipboard.write([new ClipboardItem({ 'image/png': png })]);
    copyState.value = 'copied';
    setTimeout(() => {
      if (copyState.value === 'copied') copyState.value = null;
    }, 2000);
  } catch (err) {
    console.error('Failed to copy club day card:', err);
    copyState.value = null;
    error.value = useShareSheet
      ? 'Failed to copy to clipboard. Try Save image instead.'
      : 'Failed to copy to clipboard. Try Download PNG instead.';
  } finally {
    busy.value = false;
  }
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
      const file = new File([blob], outName.value, { type: 'image/png' });
      try {
        await share(file);
      } catch {
        downloadBlob(blob, outName.value);
      }
    } else {
      downloadBlob(blob, outName.value);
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
/* Shown at 300px wide (a 4:5 post or a 9:16 Story): fits a 360px phone. */
.cd-preview {
  width: 300px;
  max-width: 100%;
  overflow: hidden;
  border-radius: 8px;
}
.cd-scaler {
  width: 1080px;
  transform: scale(0.27778);
  transform-origin: top left;
}
.cd-capture-host {
  position: fixed;
  left: -20000px;
  top: 0;
  width: 1080px;
  pointer-events: none;
}
</style>
