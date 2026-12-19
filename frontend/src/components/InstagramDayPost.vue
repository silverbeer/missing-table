<template>
  <!--
    Post a club's or team's Fest day to the MissingTable Instagram Stories
    (SB-2019). A person starts every post, and sees each Story drawn before
    it posts (SB-2039). Shown only when the API says this
    viewer may post this day (admins only, to start) and there is something
    to post.
  -->
  <div v-if="state?.available" class="shrink-0" data-testid="ig-day-post">
    <button
      type="button"
      class="h-11 px-4 rounded-full border border-line bg-card text-sm font-semibold text-fg hover:border-brand-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
      data-testid="ig-day-post-open"
      @click="openSheet"
    >
      Post to Instagram
    </button>

    <div
      v-if="sheetOpen"
      class="fixed inset-0 z-overlay flex items-end sm:items-center justify-center bg-black/60 p-3"
      @click.self="closeSheet"
    >
      <div
        class="w-full max-w-sm max-h-full overflow-y-auto rounded-xl bg-card text-fg shadow-xl p-4"
        role="dialog"
        aria-modal="true"
        aria-label="Post to Instagram"
        data-testid="ig-day-post-sheet"
      >
        <h2 class="text-base font-bold">Post to Instagram</h2>
        <p
          v-if="state.subject"
          class="mt-1 text-sm font-semibold"
          data-testid="ig-day-subject"
        >
          {{ state.subject }}
        </p>
        <p class="mt-1 text-sm text-fg-muted">
          Posts publicly to @getmissingtable Stories:
        </p>
        <!-- SB-2039: every IG post is previewed. Each Story is drawn here
             exactly as it will post; several can each be left out (SB-2031). -->
        <ul class="mt-3 grid grid-cols-2 gap-3" data-testid="ig-day-stories">
          <li
            v-for="s in state.stories"
            :key="s.template"
            class="flex flex-col gap-1.5"
            data-testid="ig-day-story"
            :data-template="s.template"
          >
            <div
              class="aspect-[9/16] w-full overflow-hidden rounded-lg bg-surface-alt flex items-center justify-center text-center"
            >
              <img
                v-if="previews[s.template]?.status === 'ok'"
                :src="previews[s.template].url"
                :alt="`${s.label} Story preview`"
                class="w-full h-full object-cover"
                data-testid="ig-day-preview"
              />
              <p
                v-else-if="previews[s.template]?.status === 'none'"
                class="px-2 text-xs text-fg-muted"
                data-testid="ig-day-preview-none"
              >
                Nothing to post here; skipped.
              </p>
              <p
                v-else-if="previews[s.template]?.status === 'error'"
                class="px-2 text-xs text-fg-muted"
                data-testid="ig-day-preview-error"
              >
                Couldn't draw it.
                <button
                  type="button"
                  class="underline"
                  @click="loadPreview(s.template)"
                >
                  Try again
                </button>
              </p>
              <p v-else class="px-2 text-xs text-fg-muted">Drawing…</p>
            </div>
            <label
              v-if="state.stories.length > 1"
              class="flex items-center gap-2 min-h-[2.25rem] text-sm cursor-pointer"
            >
              <input
                v-model="chosen"
                type="checkbox"
                class="w-5 h-5"
                :value="s.template"
                :disabled="
                  busy || !!done || previews[s.template]?.status === 'none'
                "
                data-testid="ig-day-story-choice"
              />
              {{ s.label }}
            </label>
            <p v-else class="text-sm">{{ s.label }}</p>
          </li>
        </ul>
        <p
          v-if="lastPostedText"
          class="mt-2 text-xs text-fg-muted"
          data-testid="ig-day-last"
        >
          Last posted {{ lastPostedText }}.
        </p>
        <p
          v-if="error"
          class="mt-2 text-sm text-red-600"
          role="alert"
          data-testid="ig-day-error"
        >
          {{ error }}
        </p>
        <p
          v-if="done"
          class="mt-2 text-sm text-green-700 dark:text-green-400"
          data-testid="ig-day-done"
        >
          {{ done }}
        </p>
        <div class="mt-4 flex gap-2">
          <button
            type="button"
            class="flex-1 h-11 rounded-lg border border-line font-semibold"
            data-testid="ig-day-cancel"
            @click="closeSheet"
          >
            {{ done ? 'Close' : 'Cancel' }}
          </button>
          <button
            v-if="!done"
            type="button"
            class="flex-1 h-11 rounded-lg bg-brand-600 text-white font-semibold disabled:opacity-60"
            :disabled="!canPost"
            data-testid="ig-day-confirm"
            @click="post"
          >
            {{ busy ? 'Posting…' : 'Post' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { fetchCardPreview } from '@/utils/cardPreview';

const props = defineProps({
  tournamentId: { type: Number, required: true },
  clubId: { type: Number, default: null },
  teamId: { type: Number, default: null },
  // YYYY-MM-DD. Required for a club; for a team it only picks the match.
  date: { type: String, default: null },
  ageGroupId: { type: Number, default: null },
});

const authStore = useAuthStore();
const state = ref(null);
const sheetOpen = ref(false);
const busy = ref(false);
const error = ref('');
const done = ref('');
// The templates ticked in the sheet, all of them each time it opens.
const chosen = ref([]);
// SB-2039: each Story's preview, by template: { status, url }.
const previews = ref({});

const subject = () => {
  const s = {};
  if (props.clubId) s.club_id = props.clubId;
  if (props.teamId) s.team_id = props.teamId;
  if (props.date) s.date = props.date;
  if (props.ageGroupId) s.age_group_id = props.ageGroupId;
  return s;
};
const url = () =>
  `${getApiBaseUrl()}/api/tournaments/${props.tournamentId}/instagram-day`;

let request = 0;
const load = async () => {
  const mine = ++request;
  state.value = null;
  if (!props.clubId && !props.teamId) return;
  try {
    const q = new URLSearchParams(
      Object.entries(subject()).map(([k, v]) => [k, String(v)])
    );
    const data = await authStore.apiRequest(`${url()}?${q}`);
    if (mine === request) state.value = data;
  } catch {
    // No button is the safe answer; it is an admin extra, not the page.
    if (mine === request) state.value = null;
  }
};
watch(
  () => [
    props.tournamentId,
    props.clubId,
    props.teamId,
    props.date,
    props.ageGroupId,
  ],
  load,
  { immediate: true }
);

const timeText = iso => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? null
    : d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
};
const lastPostedText = computed(() =>
  state.value?.last_posted_at ? timeText(state.value.last_posted_at) : null
);

const revokePreviews = () => {
  for (const p of Object.values(previews.value)) {
    if (p?.url) URL.revokeObjectURL(p.url);
  }
  previews.value = {};
};
onBeforeUnmount(revokePreviews);

// Drawn from the day's anchor match and side, as post_day draws it.
const loadPreview = async template => {
  const anchor = state.value?.anchor;
  if (!anchor) {
    previews.value = { ...previews.value, [template]: { status: 'error' } };
    return;
  }
  previews.value = { ...previews.value, [template]: { status: 'loading' } };
  const card = await fetchCardPreview(anchor.match_id, {
    templates: [template],
    side: anchor.side,
  });
  if (!sheetOpen.value) {
    if (card.url) URL.revokeObjectURL(card.url);
    return;
  }
  previews.value = { ...previews.value, [template]: card };
  // A card the page will not draw (a team in no conference) is skipped by
  // the post too, so it cannot stay ticked.
  if (card.status === 'none') {
    chosen.value = chosen.value.filter(t => t !== template);
  }
};

// Post only what has been seen: every ticked Story drawn.
const canPost = computed(
  () =>
    !busy.value &&
    chosen.value.length > 0 &&
    chosen.value.every(t => previews.value[t]?.status === 'ok')
);

const openSheet = () => {
  error.value = '';
  done.value = '';
  chosen.value = (state.value?.stories || []).map(s => s.template);
  revokePreviews();
  sheetOpen.value = true;
  for (const s of state.value?.stories || []) loadPreview(s.template);
};
const closeSheet = () => {
  if (busy.value) return;
  sheetOpen.value = false;
  revokePreviews();
};

const post = async () => {
  if (!canPost.value) return;
  busy.value = true;
  error.value = '';
  try {
    const result = await authStore.apiRequest(url(), {
      method: 'POST',
      body: JSON.stringify({ ...subject(), templates: chosen.value }),
    });
    const n = result?.posted?.length || 0;
    const at = timeText(new Date().toISOString());
    // A team with no conference table posts one Story, and that is whole.
    done.value = result?.incomplete
      ? `Posted ${n} ${n === 1 ? 'Story' : 'Stories'} at ${at}; the rest did not post.`
      : `Posted at ${at}.`;
    state.value = {
      ...state.value,
      last_posted_at: new Date().toISOString(),
    };
  } catch (err) {
    error.value = err?.message || 'Could not post to Instagram. Try again.';
  } finally {
    busy.value = false;
  }
};
</script>
