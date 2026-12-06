<template>
  <!--
    Post a club's or team's Fest day to the MissingTable Instagram Stories
    (SB-2019). A person starts every post. Shown only when the API says this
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
      class="fixed inset-0 z-[1020] flex items-end sm:items-center justify-center bg-black/60 p-3"
      @click.self="closeSheet"
    >
      <div
        class="w-full max-w-sm rounded-xl bg-card text-fg shadow-xl p-4"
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
        <!-- One Story: nothing to choose. Several: each can be left out (SB-2031). -->
        <ol
          v-if="state.stories.length < 2"
          class="mt-2 list-decimal pl-5 text-sm"
          data-testid="ig-day-stories"
        >
          <li v-for="s in state.stories" :key="s.template">{{ s.label }}</li>
        </ol>
        <ul v-else class="mt-2 space-y-1 text-sm" data-testid="ig-day-stories">
          <li v-for="s in state.stories" :key="s.template">
            <label
              class="flex items-center gap-2 min-h-[2.25rem] cursor-pointer"
            >
              <input
                v-model="chosen"
                type="checkbox"
                class="w-5 h-5"
                :value="s.template"
                :disabled="busy || !!done"
                data-testid="ig-day-story-choice"
              />
              {{ s.label }}
            </label>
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
            :disabled="busy || !chosen.length"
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
import { computed, ref, watch } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';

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

const openSheet = () => {
  error.value = '';
  done.value = '';
  chosen.value = (state.value?.stories || []).map(s => s.template);
  sheetOpen.value = true;
};
const closeSheet = () => {
  if (busy.value) return;
  sheetOpen.value = false;
};

const post = async () => {
  if (busy.value || !chosen.value.length) return;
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
