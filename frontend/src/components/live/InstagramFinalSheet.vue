<template>
  <!--
    SB-2038: every Instagram post is previewed before it goes. The final-score
    post opens here when the scorer ends the match: the card exactly as it will
    post, the caption, and the suggested hashtags (SB-2037) to edit. Nothing
    publishes until Post is tapped; closing leaves it for later.
  -->
  <div
    v-if="open"
    class="ig-final-backdrop"
    data-testid="ig-final-sheet"
    @click.self="$emit('close')"
  >
    <div
      class="ig-final"
      role="dialog"
      aria-modal="true"
      aria-label="Preview the Instagram post"
    >
      <header class="ig-final-head">
        <h2>Post to Instagram</h2>
        <button
          type="button"
          class="ig-final-close"
          aria-label="Close"
          data-testid="ig-final-close"
          @click="$emit('close')"
        >
          ×
        </button>
      </header>

      <p v-if="loading" class="ig-final-muted">Loading preview…</p>

      <template v-else-if="posted">
        <p class="ig-final-done" data-testid="ig-final-posted">
          Posted to @getmissingtable.
        </p>
      </template>

      <template v-else-if="draft">
        <div class="ig-final-card">
          <img
            v-if="imageUrl"
            :src="imageUrl"
            alt="The card that will post"
            data-testid="ig-final-image"
          />
          <p v-else-if="imageError" class="ig-final-muted">
            The card could not be drawn.
            <button type="button" class="ig-final-link" @click="loadImage">
              Try again
            </button>
          </p>
          <p v-else class="ig-final-muted">Drawing the card…</p>
        </div>

        <label class="ig-final-label" for="ig-final-hashtags">Hashtags</label>
        <textarea
          id="ig-final-hashtags"
          v-model="hashtagText"
          rows="2"
          class="ig-final-input"
          autocapitalize="off"
          autocomplete="off"
          spellcheck="false"
          data-testid="ig-final-hashtags"
        ></textarea>
        <p
          v-if="parsed.error"
          class="ig-final-error"
          role="alert"
          data-testid="ig-final-hashtag-error"
        >
          {{ parsed.error }}
        </p>
        <p v-else class="ig-final-muted">
          {{ parsed.tags.length }} of {{ draft.max_hashtags }}. Separate with
          spaces or commas; the # is optional.
        </p>

        <p class="ig-final-label">Caption</p>
        <pre class="ig-final-caption" data-testid="ig-final-caption">{{
          caption
        }}</pre>

        <p
          v-if="error"
          class="ig-final-error"
          role="alert"
          data-testid="ig-final-error"
        >
          {{ error }}
        </p>

        <button
          type="button"
          class="ig-final-post"
          :disabled="!canPost"
          data-testid="ig-final-post"
          @click="post"
        >
          {{ busy ? 'Posting…' : 'Post' }}
        </button>
      </template>

      <p v-else-if="error" class="ig-final-error" role="alert">{{ error }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { finalCaption, parseHashtags } from '@/utils/instagramCaption';

const props = defineProps({
  open: { type: Boolean, default: false },
  matchId: { type: Number, required: true },
});
const emit = defineEmits(['close', 'posted']);

const authStore = useAuthStore();
const loading = ref(false);
const busy = ref(false);
const error = ref('');
const draft = ref(null);
const posted = ref(false);
const hashtagText = ref('');
const imageUrl = ref(null);
const imageError = ref(false);

const base = () =>
  `${getApiBaseUrl()}/api/matches/${props.matchId}/live/instagram-final`;

const parsed = computed(() =>
  parseHashtags(hashtagText.value, draft.value?.max_hashtags ?? 30)
);
const caption = computed(() =>
  finalCaption(draft.value, parsed.value.error ? [] : parsed.value.tags)
);
const canPost = computed(
  () => !busy.value && !!imageUrl.value && !parsed.value.error && !!draft.value
);

const revoke = () => {
  if (imageUrl.value) URL.revokeObjectURL(imageUrl.value);
  imageUrl.value = null;
};

// The card the server will post: the same renderer, templates in the same
// order (a non-Fest match's fest-post is a 422, then the stadium card).
const loadImage = async () => {
  revoke();
  imageError.value = false;
  const token = localStorage.getItem('auth_token');
  for (const template of draft.value?.templates || []) {
    try {
      const q = new URLSearchParams({ template, mode: 'result' });
      const res = await fetch(
        `${getApiBaseUrl()}/api/matches/${props.matchId}/share-card?${q}`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      if (res.status === 422) continue;
      if (!res.ok) break;
      imageUrl.value = URL.createObjectURL(await res.blob());
      return;
    } catch {
      break;
    }
  }
  imageError.value = true;
};

const load = async () => {
  loading.value = true;
  error.value = '';
  draft.value = null;
  try {
    draft.value = await authStore.apiRequest(base());
    posted.value = !!draft.value?.posted;
    hashtagText.value = (draft.value?.hashtags || [])
      .map(t => `#${t}`)
      .join(' ');
  } catch (err) {
    error.value = err?.message || 'Could not load the preview.';
  } finally {
    loading.value = false;
  }
  if (draft.value && !posted.value) loadImage();
};

watch(
  () => props.open,
  isOpen => {
    if (isOpen) load();
    else revoke();
  },
  { immediate: true }
);
onBeforeUnmount(revoke);

const post = async () => {
  if (!canPost.value) return;
  busy.value = true;
  error.value = '';
  try {
    await authStore.apiRequest(base(), {
      method: 'POST',
      body: JSON.stringify({ hashtags: parsed.value.tags }),
    });
    posted.value = true;
    emit('posted');
  } catch (err) {
    error.value = err?.message || 'Instagram did not accept the post.';
  } finally {
    busy.value = false;
  }
};
</script>

<style scoped>
.ig-final-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1020;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  background: rgba(0, 0, 0, 0.6);
}
@media (min-width: 640px) {
  .ig-final-backdrop {
    align-items: center;
  }
}
.ig-final {
  width: 100%;
  max-width: 420px;
  max-height: 92vh;
  overflow-y: auto;
  padding: 16px;
  border-radius: 16px 16px 0 0;
  background: #16162e;
  color: white;
}
@media (min-width: 640px) {
  .ig-final {
    border-radius: 16px;
  }
}
.ig-final-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}
.ig-final-head h2 {
  font-size: 1rem;
  font-weight: 700;
}
.ig-final-close {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  font-size: 1.4rem;
}
.ig-final-card {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 120px;
  margin-bottom: 12px;
  border-radius: 8px;
  background: #0b0b1a;
  overflow: hidden;
}
.ig-final-card img {
  width: 100%;
  height: auto;
  display: block;
}
.ig-final-label {
  display: block;
  margin: 8px 0 4px;
  font-size: 0.8rem;
  font-weight: 600;
  color: #c9c9e6;
}
.ig-final-input {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid #3a3a66;
  border-radius: 8px;
  background: #0b0b1a;
  color: white;
  font-size: 16px;
}
.ig-final-caption {
  white-space: pre-wrap;
  font-family: inherit;
  font-size: 0.85rem;
  padding: 8px 10px;
  border-radius: 8px;
  background: #0b0b1a;
  color: #e6e6f5;
}
.ig-final-muted {
  font-size: 0.8rem;
  color: #a0a0c0;
}
.ig-final-error {
  margin-top: 6px;
  font-size: 0.85rem;
  color: #ff8a8a;
}
.ig-final-done {
  padding: 16px 0;
  font-weight: 600;
}
.ig-final-link {
  text-decoration: underline;
}
.ig-final-post {
  width: 100%;
  height: 44px;
  margin-top: 12px;
  border-radius: 10px;
  background: #e1306c;
  color: white;
  font-weight: 700;
}
.ig-final-post:disabled {
  opacity: 0.5;
}
</style>
