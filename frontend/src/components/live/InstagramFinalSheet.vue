<template>
  <!--
    SB-2038: every Instagram post is previewed before it goes. The final-score
    post opens here when the scorer ends the match: the card exactly as it will
    post, the caption, and the suggested hashtags (SB-2037) to edit. Nothing
    publishes until Post is tapped; closing leaves it for later.
  -->
  <AppDialog
    v-if="open"
    title="Post to Instagram"
    data-testid="ig-final-sheet"
    @close="$emit('close')"
  >
    <EmptyState v-if="loading" role="status">Loading preview…</EmptyState>

    <AppNotice v-else-if="posted" tone="success" data-testid="ig-final-posted"
      >Posted to @getmissingtable.</AppNotice
    >

    <template v-else-if="draft">
      <img
        v-if="imageUrl"
        :src="imageUrl"
        alt="The card that will post"
        class="mx-auto w-full max-w-[320px] rounded-lg"
        data-testid="ig-final-image"
      />
      <EmptyState v-else-if="imageError" role="alert">
        The card could not be drawn.
        <template #actions>
          <AppButton @click="loadImage">Try again</AppButton>
        </template>
      </EmptyState>
      <EmptyState v-else role="status">Drawing the card…</EmptyState>

      <AppField
        label="Hashtags"
        for="ig-final-hashtags"
        :hint="
          parsed.error
            ? null
            : `${parsed.tags.length} of ${draft.max_hashtags}. Separate with spaces or commas; the # is optional.`
        "
      >
        <AppInput
          id="ig-final-hashtags"
          v-model="hashtagText"
          multiline
          rows="2"
          autocapitalize="off"
          autocomplete="off"
          spellcheck="false"
          data-testid="ig-final-hashtags"
        />
      </AppField>
      <AppNotice v-if="parsed.error" data-testid="ig-final-hashtag-error">{{
        parsed.error
      }}</AppNotice>

      <div>
        <h4 class="mb-1 text-sm font-semibold">Caption</h4>
        <pre
          class="whitespace-pre-wrap break-words rounded-lg bg-surface-alt p-3 font-sans text-sm"
          data-testid="ig-final-caption"
          >{{ caption }}</pre>
      </div>
      <AppNotice v-if="error" data-testid="ig-final-error">{{
        error
      }}</AppNotice>
    </template>

    <AppNotice v-else-if="error">{{ error }}</AppNotice>

    <template #footer>
      <AppButton data-testid="ig-final-close" @click="$emit('close')">{{
        posted ? 'Close' : 'Not now'
      }}</AppButton>
      <AppButton
        v-if="draft && !posted"
        variant="primary"
        :disabled="!canPost"
        data-testid="ig-final-post"
        @click="post"
        >{{ busy ? 'Posting…' : 'Post' }}</AppButton
      >
    </template>
  </AppDialog>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { finalCaption, parseHashtags } from '@/utils/instagramCaption';
import { fetchCardPreview } from '@/utils/cardPreview';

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
  const card = await fetchCardPreview(props.matchId, {
    templates: draft.value?.templates || [],
    mode: 'result',
  });
  if (card.status === 'ok') imageUrl.value = card.url;
  else imageError.value = true;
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
