<template>
  <!--
    SB-2082: an admin posts the Match of the Day card, as previewed above,
    to @getmissingtable's Story. Hidden for everyone else, and for a match
    that is not a Match of the Day.
  -->
  <div v-if="state?.available" class="ig-motd-post" data-testid="ig-motd-post">
    <p
      v-if="postedText"
      class="ig-motd-post__done"
      data-testid="ig-motd-posted"
    >
      Posted to the Story at {{ postedText }}.
    </p>

    <template v-else-if="confirming">
      <p class="ig-motd-post__ask">
        Post this card to the MissingTable Instagram Story?
      </p>
      <div class="ig-motd-post__row">
        <button
          type="button"
          class="ig-action-button ig-action-secondary"
          data-testid="ig-motd-cancel"
          :disabled="busy"
          @click="confirming = false"
        >
          Cancel
        </button>
        <button
          type="button"
          class="ig-action-button ig-action-primary"
          data-testid="ig-motd-confirm"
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
        class="ig-action-button ig-action-primary ig-motd-post__open"
        data-testid="ig-motd-open"
        :disabled="photoChosen"
        @click="open"
      >
        Post to Instagram Story
      </button>
      <!-- The Story is drawn server-side without a photo, so a card with one
           would not be the card that posts. -->
      <p
        v-if="photoChosen"
        class="ig-motd-post__hint"
        data-testid="ig-motd-photo-hint"
      >
        Stories post without a photo. Close and reopen to post this card without
        one.
      </p>
    </template>

    <p v-if="error" class="ig-error" data-testid="ig-motd-error">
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
  // A photo is on the card: the server cannot post that card.
  photoChosen: { type: Boolean, default: false },
});

const authStore = useAuthStore();
const state = ref(null);
const confirming = ref(false);
const busy = ref(false);
const error = ref('');

const url = () =>
  `${getApiBaseUrl()}/api/matches/${props.matchId}/instagram-motd-story`;

let request = 0;
const load = async () => {
  const mine = ++request;
  state.value = null;
  confirming.value = false;
  error.value = '';
  try {
    const data = await authStore.apiRequest(url());
    if (mine === request) state.value = data;
  } catch {
    // No button is the safe answer; it is an admin extra, not the card.
    if (mine === request) state.value = null;
  }
};
watch(() => props.matchId, load, { immediate: true });

const postedText = computed(() => {
  const at = state.value?.posted_at;
  if (at === null || at === undefined) return null;
  const d = new Date(at);
  // Posted, but before the time was recorded.
  if (!at || Number.isNaN(d.getTime())) return 'an earlier time';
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
    const result = await authStore.apiRequest(url(), { method: 'POST' });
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
.ig-motd-post {
  margin-top: 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.ig-motd-post__row {
  display: flex;
  gap: 0.5rem;
  justify-content: flex-end;
}

.ig-motd-post__open {
  align-self: flex-end;
}

.ig-motd-post__ask,
.ig-motd-post__done,
.ig-motd-post__hint {
  margin: 0;
  font-size: 0.875rem;
  color: rgb(var(--color-fg));
  text-align: right;
}

.ig-motd-post__hint {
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
