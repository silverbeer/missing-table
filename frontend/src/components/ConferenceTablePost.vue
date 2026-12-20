<template>
  <!--
    SB-2103: from the Conference page, an admin posts the cross-conference
    table (SB-1971) to @getmissingtable's Story with one conference lit — how
    strong and deep it is at Fest. The page's own filter decides the table:
    one age group, or all ages. Hidden for everyone else. Previewed first
    (SB-2039): the sheet draws the card exactly as it will post.
  -->
  <StoryPostSheet
    v-if="offered"
    id="conf-table"
    class="mt-3"
    :open="sheetOpen"
    :subject="state?.subject"
    :preview="preview"
    :unavailable="
      state && !state.available
        ? 'This conference has no matches to post here.'
        : null
    "
    :posted-at="state?.last_posted_at"
    :error="error"
    :busy="busy"
    @open="openSheet"
    @close="closeSheet"
    @draw="drawPreview"
    @post="post"
  >
    <AppField label="Conference to highlight" for="conf-table-conference">
      <AppSelect
        id="conf-table-conference"
        v-model="conferenceId"
        class="w-full"
        data-testid="conf-table-conference"
      >
        <option v-for="c in conferences" :key="c.id" :value="c.id">
          {{ c.name }}
        </option>
      </AppSelect>
    </AppField>
    <AppField v-if="days.length" label="Table as of" for="conf-table-through">
      <AppSelect
        id="conf-table-through"
        v-model="through"
        class="w-full"
        data-testid="conf-table-through"
      >
        <option :value="null">Now: every result so far</option>
        <option v-for="d in days" :key="d.date" :value="d.date">
          {{ throughLabel(d.date, d.day) }}
        </option>
      </AppSelect>
    </AppField>
  </StoryPostSheet>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { fetchCardPreview } from '@/utils/cardPreview';
import { throughLabel } from '@/utils/festConferenceCard';
import StoryPostSheet from './ig/StoryPostSheet.vue';
import AppField from './ui/AppField.vue';
import AppSelect from './ui/AppSelect.vue';

const props = defineProps({
  tournamentId: { type: Number, required: true },
  // The page's age group; null is every age group.
  ageGroupId: { type: Number, default: null },
  // [{ id, name }]: the table's conferences, in its order.
  conferences: { type: Array, default: () => [] },
  // Lit first: the page's chosen conference, else the viewer's own.
  initialConferenceId: { type: Number, default: null },
  // [{ date: YYYY-MM-DD, day: 1 }]: days with a result (SB-2112). A table
  // can post as it stood after one, e.g. after Day 1 while Day 2 is on.
  days: { type: Array, default: () => [] },
});

const authStore = useAuthStore();
const conferenceId = ref(null);
// null: the table now; a day: as it stood after it (SB-2112).
const through = ref(null);
const state = ref(null);
// Whether this viewer may post at all: asked once, for the first conference.
const offered = ref(false);
const sheetOpen = ref(false);
const preview = ref({ status: 'loading' });
const busy = ref(false);
const error = ref('');

const url = () =>
  `${getApiBaseUrl()}/api/tournaments/${props.tournamentId}/instagram-conference-table`;

const pickInitial = () => {
  const ids = props.conferences.map(c => c.id);
  return ids.includes(props.initialConferenceId)
    ? props.initialConferenceId
    : (ids[0] ?? null);
};

const ask = async id => {
  const q = new URLSearchParams({ conference_id: String(id) });
  if (props.ageGroupId != null) q.set('age_group_id', String(props.ageGroupId));
  if (through.value) q.set('through', through.value);
  try {
    return await authStore.apiRequest(`${url()}?${q}`);
  } catch {
    // No button is the safe answer; it is an admin extra.
    return null;
  }
};

let request = 0;
const load = async () => {
  const mine = ++request;
  error.value = '';
  const id = conferenceId.value;
  if (id == null) {
    state.value = null;
    return;
  }
  const answer = await ask(id);
  if (mine !== request) return;
  state.value = answer;
  if (answer?.available) offered.value = true;
  if (sheetOpen.value) drawPreview();
};

// A new table (age group, league, tournament): start again from its pick.
watch(
  () => [
    props.tournamentId,
    props.ageGroupId,
    props.conferences.map(c => c.id).join(','),
  ],
  () => {
    offered.value = false;
    conferenceId.value = pickInitial();
    if (through.value && !props.days.some(d => d.date === through.value))
      through.value = null;
    load();
  },
  { immediate: true }
);
watch(conferenceId, (now, before) => {
  if (before != null && now !== before) load();
});
watch(through, () => load());

const revoke = () => {
  if (preview.value.url) URL.revokeObjectURL(preview.value.url);
};

const drawPreview = async () => {
  revoke();
  const s = state.value;
  if (!s?.available || !s.anchor) {
    preview.value = { status: s ? 'none' : 'error' };
    return;
  }
  preview.value = { status: 'loading' };
  const wanted = conferenceId.value;
  const wantedDay = through.value;
  const card = await fetchCardPreview(s.anchor.match_id, {
    templates: [s.template],
    side: s.anchor.side,
    through: wantedDay,
  });
  if (
    !sheetOpen.value ||
    conferenceId.value !== wanted ||
    through.value !== wantedDay
  ) {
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

onBeforeUnmount(revoke);

const post = async () => {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  try {
    const body = { conference_id: conferenceId.value };
    if (props.ageGroupId != null) body.age_group_id = props.ageGroupId;
    if (through.value) body.through = through.value;
    const result = await authStore.apiRequest(url(), {
      method: 'POST',
      body: JSON.stringify(body),
    });
    state.value = {
      ...state.value,
      last_posted_at: result?.posted_at || new Date().toISOString(),
    };
  } catch (err) {
    error.value = err?.message || 'Could not post to Instagram. Try again.';
  } finally {
    busy.value = false;
  }
};
</script>
