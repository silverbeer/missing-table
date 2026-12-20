<template>
  <div v-if="state" :data-testid="id">
    <template v-if="confirming">
      <p class="text-center text-sm text-fg">
        Post this card to the MissingTable Instagram Story?
      </p>
      <div class="mt-2 grid grid-cols-2 gap-2">
        <AppButton
          :data-testid="`${id}-cancel`"
          :disabled="busy"
          @click="confirming = false"
        >
          Cancel
        </AppButton>
        <AppButton
          variant="primary"
          :data-testid="`${id}-confirm`"
          :disabled="busy"
          @click="post"
        >
          {{ busy ? 'Posting…' : 'Post' }}
        </AppButton>
      </div>
    </template>
    <AppButton
      v-else
      class="w-full"
      :data-testid="`${id}-open`"
      :disabled="disabled"
      @click="open"
    >
      {{
        postedAt ? 'Post to Instagram Story again' : 'Post to Instagram Story'
      }}
    </AppButton>

    <p
      v-if="postedAt"
      class="mt-2 text-center text-xs text-fg-muted"
      :data-testid="`${id}-posted`"
    >
      Last posted to the Story at {{ clock(postedAt) }}.
    </p>
    <AppNotice v-if="error" class="mt-2" :data-testid="`${id}-error`">
      {{ error }}
    </AppNotice>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { clock } from '@/utils/dates';
import AppButton from '../ui/AppButton.vue';
import AppNotice from '../ui/AppNotice.vue';

/**
 * An admin posts the card shown above to @getmissingtable's Story (SB-2255),
 * after one more yes. Hidden unless the API says this viewer may. A card can
 * be posted again as scores move, so "posted" is shown, not locked.
 */
const props = defineProps({
  // Starts every test id.
  id: { type: String, required: true },
  // GET with `query` says whether it can be posted; POST with `body()` does it.
  path: { type: String, required: true },
  query: { type: Object, required: true },
  // Returns the request body: JSON, or a FormData with the drawn card.
  body: { type: Function, required: true },
  // Whether the API's answer offers this very card.
  offers: { type: Function, default: data => !!data?.available },
  // The card is not ready to draw.
  disabled: { type: Boolean, default: false },
});

const authStore = useAuthStore();
const state = ref(null);
const confirming = ref(false);
const busy = ref(false);
const error = ref('');

const url = computed(() => `${getApiBaseUrl()}${props.path}`);
const subject = computed(
  () => `${url.value}?${new URLSearchParams(props.query)}`
);
const postedAt = computed(
  () => state.value?.last_posted_at ?? state.value?.posted_at ?? null
);

const load = async () => {
  const asked = subject.value;
  state.value = null;
  confirming.value = false;
  error.value = '';
  let data = null;
  try {
    data = await authStore.apiRequest(asked);
  } catch {
    // No button is the safe answer; it is an admin extra, not the card.
  }
  if (asked === subject.value) state.value = props.offers(data) ? data : null;
};
watch(subject, load, { immediate: true });

const open = () => {
  error.value = '';
  confirming.value = true;
};

const post = async () => {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  const posting = subject.value;
  try {
    const result = await authStore.apiRequest(url.value, {
      method: 'POST',
      body: await props.body(),
    });
    // Another card was chosen meanwhile: this answer is not about it.
    if (posting !== subject.value) return;
    state.value = {
      ...state.value,
      last_posted_at: result?.posted_at || new Date().toISOString(),
    };
    confirming.value = false;
  } catch (err) {
    if (posting !== subject.value) return;
    error.value = err?.message || 'Could not post to Instagram. Try again.';
  } finally {
    busy.value = false;
  }
};
</script>
