<template>
  <!--
    SB-2085: an admin posts the Club Day Story card, as previewed above in
    the share modal, to @getmissingtable's Story (SB-2019's day post). Hidden
    for everyone else and for a day with nothing to post. A day can be
    posted again later (its record changes as matches finish), so "posted"
    is shown, not locked.
  -->
  <div v-if="state?.available" class="mt-3" data-testid="club-day-post">
    <template v-if="confirming">
      <p class="text-sm text-fg text-center">
        Post this card to the MissingTable Instagram Story?
      </p>
      <div class="mt-2 grid grid-cols-2 gap-2">
        <button
          type="button"
          class="h-11 rounded-lg border border-line bg-card text-fg font-semibold disabled:opacity-60"
          data-testid="club-day-post-cancel"
          :disabled="busy"
          @click="confirming = false"
        >
          Cancel
        </button>
        <button
          type="button"
          class="h-11 rounded-lg bg-brand-600 text-white font-semibold disabled:opacity-60"
          data-testid="club-day-post-confirm"
          :disabled="busy"
          @click="post"
        >
          {{ busy ? 'Posting…' : 'Post' }}
        </button>
      </div>
    </template>
    <button
      v-else
      type="button"
      class="w-full h-11 rounded-lg border border-brand-600 text-brand-600 font-semibold hover:bg-brand-50 dark:hover:bg-brand-900/30"
      data-testid="club-day-post-open"
      @click="open"
    >
      Post to Instagram Story
    </button>

    <p
      v-if="postedText"
      class="mt-2 text-xs text-fg-muted text-center"
      data-testid="club-day-posted"
    >
      Posted to the Story at {{ postedText }}.
    </p>
    <p
      v-if="error"
      class="mt-2 text-sm text-red-600 text-center"
      data-testid="club-day-post-error"
    >
      {{ error }}
    </p>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';

const TEMPLATE = 'club-day-story';

const props = defineProps({
  tournamentId: { type: Number, required: true },
  clubId: { type: Number, required: true },
  date: { type: String, required: true },
});

const authStore = useAuthStore();
const state = ref(null);
const confirming = ref(false);
const busy = ref(false);
const error = ref('');

const url = () =>
  `${getApiBaseUrl()}/api/tournaments/${props.tournamentId}/instagram-day`;

let request = 0;
const load = async () => {
  const mine = ++request;
  state.value = null;
  confirming.value = false;
  error.value = '';
  try {
    const q = new URLSearchParams({
      club_id: String(props.clubId),
      date: props.date,
    });
    const data = await authStore.apiRequest(`${url()}?${q}`);
    // Only a day whose post includes the Story card shown above.
    const offers = (data?.stories || []).some(s => s.template === TEMPLATE);
    if (mine === request) state.value = offers ? data : null;
  } catch {
    // No button is the safe answer; it is an admin extra, not the card.
    if (mine === request) state.value = null;
  }
};
watch(() => [props.tournamentId, props.clubId, props.date], load, {
  immediate: true,
});

const postedText = computed(() => {
  const at = state.value?.last_posted_at;
  if (!at) return null;
  const d = new Date(at);
  return Number.isNaN(d.getTime())
    ? null
    : d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
});

const open = () => {
  error.value = '';
  confirming.value = true;
};

const post = async () => {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  try {
    await authStore.apiRequest(url(), {
      method: 'POST',
      body: JSON.stringify({
        club_id: props.clubId,
        date: props.date,
        templates: [TEMPLATE],
      }),
    });
    state.value = {
      ...state.value,
      last_posted_at: new Date().toISOString(),
    };
    confirming.value = false;
  } catch (err) {
    error.value = err?.message || 'Could not post to Instagram. Try again.';
  } finally {
    busy.value = false;
  }
};
</script>
