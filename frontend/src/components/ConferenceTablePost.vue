<template>
  <!--
    SB-2103: from the Conference page, an admin posts the cross-conference
    table (SB-1971) to @getmissingtable's Story with one conference lit — how
    strong and deep it is at Fest. The page's own filter decides the table:
    one age group, or all ages. Hidden for everyone else. Previewed first
    (SB-2039): the sheet draws the card exactly as it will post.
  -->
  <div v-if="offered" class="mt-3" data-testid="conf-table-post">
    <button
      type="button"
      class="inline-flex items-center gap-1.5 h-9 px-3 text-sm font-semibold rounded-lg border border-line bg-card text-fg hover:bg-surface-alt"
      data-testid="conf-table-post-open"
      @click="openSheet"
    >
      <span class="text-pink-600 dark:text-pink-400" aria-hidden="true">◎</span>
      Post to Instagram
    </button>

    <div
      v-if="sheetOpen"
      class="fixed inset-0 z-overlay flex items-end sm:items-center justify-center bg-black/50"
      data-testid="conf-table-sheet"
      @click.self="closeSheet"
    >
      <div
        class="w-full sm:max-w-md max-h-[92vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl bg-card p-4 space-y-3"
        role="dialog"
        aria-modal="true"
        aria-labelledby="conf-table-title"
      >
        <div class="flex items-center justify-between">
          <h2 id="conf-table-title" class="text-base font-semibold text-fg">
            Post to Instagram Story
          </h2>
          <button
            type="button"
            class="h-9 w-9 rounded-lg text-fg-muted hover:bg-surface-alt"
            aria-label="Close"
            data-testid="conf-table-close"
            @click="closeSheet"
          >
            ✕
          </button>
        </div>

        <label class="block text-sm text-fg">
          <span class="block mb-1 font-semibold">Conference to highlight</span>
          <select
            v-model.number="conferenceId"
            class="w-full h-10 rounded-lg border border-line bg-card text-fg px-2"
            data-testid="conf-table-conference"
          >
            <option v-for="c in conferences" :key="c.id" :value="c.id">
              {{ c.name }}
            </option>
          </select>
        </label>

        <label v-if="days.length" class="block text-sm text-fg">
          <span class="block mb-1 font-semibold">Table as of</span>
          <select
            v-model="through"
            class="w-full h-10 rounded-lg border border-line bg-card text-fg px-2"
            data-testid="conf-table-through"
          >
            <option :value="null">Now: every result so far</option>
            <option v-for="d in days" :key="d.date" :value="d.date">
              {{ throughLabel(d.date, d.day) }}
            </option>
          </select>
        </label>

        <p
          v-if="state?.subject"
          class="text-sm text-fg text-center"
          data-testid="conf-table-subject"
        >
          {{ state.subject }}
        </p>

        <div
          class="mx-auto w-full max-w-[240px] aspect-[9/16] rounded-lg bg-surface-alt overflow-hidden flex items-center justify-center"
        >
          <img
            v-if="preview.status === 'ok'"
            :src="preview.url"
            alt="The Story card as it will post"
            class="w-full h-full object-contain"
            data-testid="conf-table-preview"
          />
          <div
            v-else-if="preview.status === 'loading'"
            class="text-xs text-fg-muted"
          >
            Drawing the card…
          </div>
          <p
            v-else-if="state && !state.available"
            class="px-3 text-center text-xs text-fg-muted"
            data-testid="conf-table-unavailable"
          >
            This conference has no matches to post here.
          </p>
          <div v-else class="text-center text-xs text-fg-muted space-y-1">
            <p>The card could not be drawn.</p>
            <button
              type="button"
              class="underline"
              data-testid="conf-table-retry"
              @click="drawPreview"
            >
              Try again
            </button>
          </div>
        </div>

        <p
          v-if="postedText"
          class="text-xs text-fg-muted text-center"
          data-testid="conf-table-posted"
        >
          Last posted to the Story at {{ postedText }}.
        </p>
        <p
          v-if="error"
          class="text-sm text-red-600 text-center"
          data-testid="conf-table-error"
        >
          {{ error }}
        </p>

        <button
          type="button"
          class="w-full h-11 rounded-lg bg-brand-600 text-white font-semibold disabled:opacity-60"
          data-testid="conf-table-confirm"
          :disabled="busy || preview.status !== 'ok'"
          @click="post"
        >
          {{ busy ? 'Posting…' : 'Post' }}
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
import { throughLabel } from '@/utils/festConferenceCard';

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

const postedText = computed(() => {
  const at = state.value?.last_posted_at;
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
