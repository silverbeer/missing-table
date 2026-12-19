<template>
  <!--
    SB-2102: an admin posts a conference's Fest day — one age group, stage
    and conference on one day — to @getmissingtable's Story: the schedule
    before play, the results after. Hidden for everyone else and for a day
    with nothing to post. Every post is previewed first (SB-2039): the sheet
    draws the card exactly as it will post.
  -->
  <div v-if="offered" class="inline-flex" data-testid="conf-day-post">
    <button
      type="button"
      class="inline-flex items-center gap-1.5 h-9 px-3 text-sm font-semibold rounded-lg border border-line bg-card text-fg hover:bg-surface-alt"
      data-testid="conf-day-post-open"
      @click="openSheet"
    >
      <span class="text-pink-600 dark:text-pink-400" aria-hidden="true">◎</span>
      Post to Instagram
    </button>

    <div
      v-if="sheetOpen"
      class="fixed inset-0 z-overlay flex items-end sm:items-center justify-center bg-black/50"
      data-testid="conf-day-sheet"
      @click.self="closeSheet"
    >
      <div
        class="w-full sm:max-w-md max-h-[92vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl bg-card p-4 space-y-3"
        role="dialog"
        aria-modal="true"
        aria-labelledby="conf-day-title"
      >
        <div class="flex items-center justify-between">
          <h2 id="conf-day-title" class="text-base font-semibold text-fg">
            Post to Instagram Story
          </h2>
          <button
            type="button"
            class="h-9 w-9 rounded-lg text-fg-muted hover:bg-surface-alt"
            aria-label="Close"
            data-testid="conf-day-close"
            @click="closeSheet"
          >
            ✕
          </button>
        </div>

        <div
          class="grid grid-cols-2 gap-1 rounded-lg bg-surface-alt p-1"
          role="tablist"
        >
          <button
            v-for="m in MODES"
            :key="m.value"
            type="button"
            role="tab"
            :aria-selected="mode === m.value"
            :disabled="!states[m.value]?.available"
            :data-testid="`conf-day-mode-${m.value}`"
            class="h-9 rounded-md text-sm font-semibold disabled:opacity-40"
            :class="
              mode === m.value ? 'bg-card text-fg shadow-sm' : 'text-fg-muted'
            "
            @click="setMode(m.value)"
          >
            {{ m.label }}
          </button>
        </div>

        <p
          v-if="current?.subject"
          class="text-sm text-fg text-center"
          data-testid="conf-day-subject"
        >
          {{ current.subject }}
        </p>

        <div
          class="mx-auto w-full max-w-[240px] aspect-[9/16] rounded-lg bg-surface-alt overflow-hidden flex items-center justify-center"
        >
          <img
            v-if="preview.status === 'ok'"
            :src="preview.url"
            alt="The Story card as it will post"
            class="w-full h-full object-contain"
            data-testid="conf-day-preview"
          />
          <div
            v-else-if="preview.status === 'loading'"
            class="text-xs text-fg-muted"
          >
            Drawing the card…
          </div>
          <div v-else class="text-center text-xs text-fg-muted space-y-1">
            <p>The card could not be drawn.</p>
            <button
              type="button"
              class="underline"
              data-testid="conf-day-retry"
              @click="drawPreview"
            >
              Try again
            </button>
          </div>
        </div>

        <p
          v-if="postedText"
          class="text-xs text-fg-muted text-center"
          data-testid="conf-day-posted"
        >
          {{ modeLabel }} last posted to the Story at {{ postedText }}.
        </p>
        <p
          v-if="error"
          class="text-sm text-red-600 text-center"
          data-testid="conf-day-error"
        >
          {{ error }}
        </p>

        <button
          type="button"
          class="w-full h-11 rounded-lg bg-brand-600 text-white font-semibold disabled:opacity-60"
          data-testid="conf-day-confirm"
          :disabled="busy || preview.status !== 'ok'"
          @click="post"
        >
          {{ busy ? 'Posting…' : `Post the ${modeLabel.toLowerCase()}` }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { fetchCardPreview } from '@/utils/cardPreview';

const TEMPLATE = 'fest-conference-day-story';
const MODES = [
  { value: 'schedule', label: 'Schedule', card: 'preview' },
  { value: 'results', label: 'Results', card: 'result' },
];

const props = defineProps({
  tournamentId: { type: Number, required: true },
  ageGroupId: { type: Number, required: true },
  stage: { type: String, required: true },
  conferenceId: { type: Number, required: true },
  // YYYY-MM-DD
  date: { type: String, required: true },
});

const authStore = useAuthStore();
const states = ref({});
const mode = ref('schedule');
const sheetOpen = ref(false);
const preview = ref({ status: 'loading' });
const busy = ref(false);
const error = ref('');

const url = () =>
  `${getApiBaseUrl()}/api/tournaments/${props.tournamentId}/instagram-conference-day`;

const offered = computed(() =>
  MODES.some(m => states.value[m.value]?.available)
);
const current = computed(() => states.value[mode.value] || null);
const modeLabel = computed(
  () => MODES.find(m => m.value === mode.value)?.label || ''
);

let request = 0;
const load = async () => {
  const mine = ++request;
  states.value = {};
  error.value = '';
  const ask = async m => {
    const q = new URLSearchParams({
      age_group_id: String(props.ageGroupId),
      stage: props.stage,
      conference_id: String(props.conferenceId),
      date: props.date,
      mode: m,
    });
    try {
      return await authStore.apiRequest(`${url()}?${q}`);
    } catch {
      // No button is the safe answer; it is an admin extra.
      return null;
    }
  };
  const [schedule, results] = await Promise.all(MODES.map(m => ask(m.value)));
  if (mine !== request) return;
  states.value = { schedule, results };
  // Once there are results, they are what an admin is after.
  mode.value = results?.available ? 'results' : 'schedule';
};
watch(
  () => [
    props.tournamentId,
    props.ageGroupId,
    props.stage,
    props.conferenceId,
    props.date,
  ],
  load,
  { immediate: true }
);

const revoke = () => {
  if (preview.value.url) URL.revokeObjectURL(preview.value.url);
};

const drawPreview = async () => {
  const anchor = current.value?.anchor;
  revoke();
  preview.value = { status: 'loading' };
  if (!anchor) {
    preview.value = { status: 'error' };
    return;
  }
  const wanted = mode.value;
  const card = await fetchCardPreview(anchor.match_id, {
    templates: [TEMPLATE],
    side: anchor.side,
    mode: MODES.find(m => m.value === wanted).card,
  });
  if (!sheetOpen.value || mode.value !== wanted) {
    if (card.url) URL.revokeObjectURL(card.url);
    return;
  }
  preview.value = card;
};

const openSheet = () => {
  error.value = '';
  sheetOpen.value = true;
  drawPreview();
};

const closeSheet = () => {
  if (busy.value) return;
  sheetOpen.value = false;
  revoke();
  preview.value = { status: 'loading' };
};

const setMode = m => {
  if (mode.value === m) return;
  mode.value = m;
  error.value = '';
  if (sheetOpen.value) drawPreview();
};

onBeforeUnmount(revoke);

const postedText = computed(() => {
  const at = current.value?.last_posted_at;
  if (!at) return null;
  const d = new Date(at);
  return Number.isNaN(d.getTime())
    ? null
    : d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
});

const post = async () => {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  const m = mode.value;
  try {
    const result = await authStore.apiRequest(url(), {
      method: 'POST',
      body: JSON.stringify({
        age_group_id: props.ageGroupId,
        stage: props.stage,
        conference_id: props.conferenceId,
        date: props.date,
        mode: m,
      }),
    });
    states.value = {
      ...states.value,
      [m]: {
        ...states.value[m],
        last_posted_at: result?.posted_at || new Date().toISOString(),
      },
    };
  } catch (err) {
    error.value = err?.message || 'Could not post to Instagram. Try again.';
  } finally {
    busy.value = false;
  }
};
</script>
