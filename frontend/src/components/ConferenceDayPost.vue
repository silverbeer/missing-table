<template>
  <!--
    SB-2102: an admin posts a conference's Fest day — one age group, stage
    and conference on one day — to @getmissingtable's Story: the schedule
    before play, the results after. Hidden for everyone else and for a day
    with nothing to post. Every post is previewed first (SB-2039): the sheet
    draws the card exactly as it will post.
  -->
  <StoryPostSheet
    v-if="offered"
    id="conf-day"
    :open="sheetOpen"
    :subject="current?.subject"
    :preview="preview"
    :posted-at="current?.last_posted_at"
    :posted-prefix="`${modeLabel} last posted`"
    :post-text="`Post the ${modeLabel.toLowerCase()}`"
    :error="error"
    :busy="busy"
    @open="openSheet"
    @close="closeSheet"
    @draw="drawPreview"
    @post="post"
  >
    <AppSegmented
      :model-value="mode"
      label="Schedule or results"
      :options="modeOptions"
      @update:model-value="setMode"
    />
  </StoryPostSheet>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { fetchCardPreview } from '@/utils/cardPreview';
import StoryPostSheet from './ig/StoryPostSheet.vue';
import AppSegmented from './ui/AppSegmented.vue';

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
const modeOptions = computed(() =>
  MODES.map(m => ({
    id: m.value,
    label: m.label,
    disabled: !states.value[m.value]?.available,
    attrs: { 'data-testid': `conf-day-mode-${m.value}` },
  }))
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
