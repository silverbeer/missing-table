<template>
  <!--
    SB-2088: an admin posts the bracket Story card, as previewed above in
    the share modal, to @getmissingtable's Story. Hidden for everyone else.
    A bracket can be posted again as results come in, so "posted" is shown,
    not locked.
  -->
  <div v-if="state?.available" class="mt-3" data-testid="bracket-post">
    <template v-if="confirming">
      <p class="text-sm text-fg text-center">
        Post this card to the MissingTable Instagram Story?
      </p>
      <div class="mt-2 grid grid-cols-2 gap-2">
        <button
          type="button"
          class="h-11 rounded-lg border border-line bg-card text-fg font-semibold disabled:opacity-60"
          data-testid="bracket-post-cancel"
          :disabled="busy"
          @click="confirming = false"
        >
          Cancel
        </button>
        <button
          type="button"
          class="h-11 rounded-lg bg-brand-600 text-white font-semibold disabled:opacity-60"
          data-testid="bracket-post-confirm"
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
      data-testid="bracket-post-open"
      @click="open"
    >
      Post to Instagram Story
    </button>

    <p
      v-if="postedText"
      class="mt-2 text-xs text-fg-muted text-center"
      data-testid="bracket-posted"
    >
      Posted to the Story at {{ postedText }}.
    </p>
    <p
      v-if="error"
      class="mt-2 text-sm text-red-600 text-center"
      data-testid="bracket-post-error"
    >
      {{ error }}
    </p>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';

const props = defineProps({
  tournamentId: { type: Number, required: true },
  ageGroupId: { type: Number, required: true },
  group: { type: String, required: true },
});

const authStore = useAuthStore();
const state = ref(null);
const confirming = ref(false);
const busy = ref(false);
const error = ref('');

const url = () =>
  `${getApiBaseUrl()}/api/tournaments/${props.tournamentId}/instagram-bracket`;

let request = 0;
const load = async () => {
  const mine = ++request;
  state.value = null;
  confirming.value = false;
  error.value = '';
  try {
    const q = new URLSearchParams({
      age_group_id: String(props.ageGroupId),
      group: props.group,
    });
    const data = await authStore.apiRequest(`${url()}?${q}`);
    if (mine === request) state.value = data?.available ? data : null;
  } catch {
    // No button is the safe answer; it is an admin extra, not the card.
    if (mine === request) state.value = null;
  }
};
watch(() => [props.tournamentId, props.ageGroupId, props.group], load, {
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
    const result = await authStore.apiRequest(url(), {
      method: 'POST',
      body: JSON.stringify({
        age_group_id: props.ageGroupId,
        group: props.group,
      }),
    });
    state.value = {
      ...state.value,
      last_posted_at: result?.posted_at || new Date().toISOString(),
    };
    confirming.value = false;
  } catch (err) {
    error.value = err?.message || 'Could not post to Instagram. Try again.';
  } finally {
    busy.value = false;
  }
};
</script>
