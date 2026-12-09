<template>
  <!--
    SB-2099: an admin posts any Fest match's Story card, as previewed above,
    in its current mode (preview or result) to @getmissingtable's Story.
    Hidden for everyone else, for a match that is not a Fest match, and for
    a result with no score. A result is posted again as the score moves, so
    the button stays after a post.
  -->
  <div
    v-if="state?.available"
    class="ig-match-story"
    data-testid="ig-match-story"
  >
    <p
      v-if="postedText && !confirming"
      class="ig-match-story__done"
      data-testid="ig-match-story-posted"
    >
      {{ modeLabel }} last posted to the Story at {{ postedText }}.
    </p>

    <template v-if="confirming">
      <p class="ig-match-story__ask">
        Post this {{ modeLabel.toLowerCase() }} card to the MissingTable
        Instagram Story?
      </p>
      <div class="ig-match-story__row">
        <button
          type="button"
          class="ig-action-button ig-action-secondary"
          data-testid="ig-match-story-cancel"
          :disabled="busy"
          @click="confirming = false"
        >
          Cancel
        </button>
        <button
          type="button"
          class="ig-action-button ig-action-primary"
          data-testid="ig-match-story-confirm"
          :disabled="busy"
          @click="post"
        >
          {{ busy ? 'Posting…' : 'Post' }}
        </button>
      </div>
    </template>

    <template v-else>
      <button
        type="button"
        class="ig-action-button ig-action-primary ig-match-story__open"
        data-testid="ig-match-story-open"
        :disabled="photoChosen"
        @click="open"
      >
        {{
          postedText
            ? 'Post to Instagram Story again'
            : 'Post to Instagram Story'
        }}
      </button>
      <!-- The Story is drawn server-side without a photo, so a card with one
           would not be the card that posts. -->
      <p
        v-if="photoChosen"
        class="ig-match-story__hint"
        data-testid="ig-match-story-photo-hint"
      >
        Stories post without a photo. Close and reopen to post this card without
        one.
      </p>
    </template>

    <p v-if="error" class="ig-error" data-testid="ig-match-story-error">
      {{ error }}
    </p>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';

const props = defineProps({
  matchId: { type: Number, required: true },
  // 'preview' (the matchup) or 'result' (the score): the modal's toggle.
  mode: { type: String, required: true },
  // A photo is on the card: the server cannot post that card.
  photoChosen: { type: Boolean, default: false },
});

const authStore = useAuthStore();
const state = ref(null);
const confirming = ref(false);
const busy = ref(false);
const error = ref('');

const url = () =>
  `${getApiBaseUrl()}/api/matches/${props.matchId}/instagram-story`;

const modeLabel = computed(() =>
  props.mode === 'result' ? 'Result' : 'Preview'
);

let request = 0;
const load = async () => {
  const mine = ++request;
  state.value = null;
  confirming.value = false;
  error.value = '';
  try {
    const data = await authStore.apiRequest(
      `${url()}?mode=${encodeURIComponent(props.mode)}`
    );
    if (mine === request) state.value = data;
  } catch {
    // No button is the safe answer; it is an admin extra, not the card.
    if (mine === request) state.value = null;
  }
};
watch(() => [props.matchId, props.mode], load, { immediate: true });

const postedText = computed(() => {
  const at = state.value?.posted_at;
  if (!at) return null;
  const d = new Date(at);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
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
      body: JSON.stringify({ mode: props.mode }),
    });
    state.value = {
      ...state.value,
      posted_at: result?.posted_at || new Date().toISOString(),
    };
    confirming.value = false;
  } catch (err) {
    error.value = err?.message || 'Could not post to Instagram. Try again.';
  } finally {
    busy.value = false;
  }
};
</script>

<style scoped>
.ig-match-story {
  margin-top: 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.ig-match-story__row {
  display: flex;
  gap: 0.5rem;
  justify-content: flex-end;
}

.ig-match-story__open {
  align-self: flex-end;
}

.ig-match-story__ask,
.ig-match-story__done,
.ig-match-story__hint {
  margin: 0;
  font-size: 0.875rem;
  color: rgb(var(--color-fg));
  text-align: right;
}

.ig-match-story__hint {
  color: rgb(var(--color-fg-muted));
}

/* The modal's button look; its styles are scoped and do not reach here. */
.ig-action-button {
  padding: 10px 18px;
  min-height: 44px;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
}

.ig-action-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.ig-action-primary {
  background: rgb(var(--color-fg));
  color: rgb(var(--color-card));
}

.ig-action-secondary {
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
  border-color: rgb(var(--color-line));
}

.ig-error {
  color: rgb(239 68 68);
  font-size: 13px;
  margin: 0;
  text-align: right;
}
</style>
