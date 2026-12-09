<template>
  <!--
    SB-2106: an admin posts the card on screen — any card, exactly as drawn
    here, photo and all — to @getmissingtable's Story. The modal hands over
    the PNG it draws for Download (`capture`), so what posts is what is
    previewed. Hidden for everyone else and for a test match. A card can be
    posted again later (a score moves), but not twice in ten minutes.
  -->
  <div
    v-if="state?.available"
    class="ig-story-post"
    data-testid="ig-story-post"
  >
    <p
      v-if="postedText && !confirming"
      class="ig-story-post__done"
      data-testid="ig-story-posted"
    >
      Last posted to the Story at {{ postedText }}.
    </p>

    <template v-if="confirming">
      <p class="ig-story-post__ask">
        Post this card to the MissingTable Instagram Story?
      </p>
      <div class="ig-story-post__row">
        <button
          type="button"
          class="ig-action-button ig-action-secondary"
          data-testid="ig-story-cancel"
          :disabled="busy"
          @click="confirming = false"
        >
          Cancel
        </button>
        <button
          type="button"
          class="ig-action-button ig-action-primary"
          data-testid="ig-story-confirm"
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
      class="ig-action-button ig-action-primary ig-story-post__open"
      data-testid="ig-story-open"
      :disabled="disabled"
      @click="open"
    >
      {{
        postedText ? 'Post to Instagram Story again' : 'Post to Instagram Story'
      }}
    </button>

    <p v-if="error" class="ig-error" data-testid="ig-story-error">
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
  // The modal's card ("fest-photo", "stadium", ...): keys the repeat guard.
  template: { type: String, required: true },
  // Draws the card as shown; resolves to a PNG Blob.
  capture: { type: Function, required: true },
  // The card is not ready to draw (a team card still loading).
  disabled: { type: Boolean, default: false },
});

const authStore = useAuthStore();
const state = ref(null);
const confirming = ref(false);
const busy = ref(false);
const error = ref('');

const url = () =>
  `${getApiBaseUrl()}/api/matches/${props.matchId}/instagram-story/image`;

let request = 0;
const load = async () => {
  const mine = ++request;
  state.value = null;
  confirming.value = false;
  error.value = '';
  try {
    const q = new URLSearchParams({ template: props.template });
    const data = await authStore.apiRequest(`${url()}?${q}`);
    if (mine === request) state.value = data;
  } catch {
    // No button is the safe answer; it is an admin extra, not the card.
    if (mine === request) state.value = null;
  }
};
watch(() => [props.matchId, props.template], load, { immediate: true });

const postedText = computed(() => {
  const at = state.value?.posted_at;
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
  const template = props.template;
  try {
    const blob = await props.capture();
    if (!blob) throw new Error('The card could not be drawn. Try again.');
    const form = new FormData();
    form.append('template', template);
    form.append('file', blob, `${template}.png`);
    const result = await authStore.apiRequest(url(), {
      method: 'POST',
      body: form,
    });
    if (template !== props.template) return;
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
.ig-story-post {
  margin-top: 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.ig-story-post__row {
  display: flex;
  gap: 0.5rem;
  justify-content: flex-end;
}

.ig-story-post__open {
  align-self: flex-end;
}

.ig-story-post__ask,
.ig-story-post__done,
.ig-story-post__hint {
  margin: 0;
  font-size: 0.875rem;
  color: rgb(var(--color-fg));
  text-align: right;
}

.ig-story-post__hint {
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
