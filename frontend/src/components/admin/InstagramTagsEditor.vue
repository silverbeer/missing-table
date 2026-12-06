<template>
  <!--
    SB-2037: an entity's Instagram handle and hashtags, inside an admin edit
    modal. Saves on its own (PATCH /api/admin/{kind}/{id}/instagram, admin
    only), so it never rides on the entity's replace-style PUT and cannot
    blank anything else. Leagues take hashtags only.
  -->
  <section
    class="mx-6 mb-4 rounded-md border border-line p-4 space-y-3"
    data-testid="instagram-tags-editor"
  >
    <div>
      <h4 class="text-sm font-semibold text-fg">Instagram</h4>
      <p class="text-xs text-fg-muted">
        Hashtags go on MT's final-score posts.
        <template v-if="hasHandle">
          The handle is only @mentioned once mentions are switched on. Check it:
          a wrong handle tags a stranger.
        </template>
      </p>
    </div>

    <p v-if="loading" class="text-xs text-fg-muted">Loading…</p>
    <template v-else>
      <div v-if="hasHandle">
        <label
          :for="`ig-handle-${kind}-${entityId}`"
          class="block text-sm font-medium text-fg mb-1"
          >Handle</label
        >
        <div class="flex items-center">
          <span class="px-2 text-fg-muted">@</span>
          <input
            :id="`ig-handle-${kind}-${entityId}`"
            v-model="handle"
            type="text"
            maxlength="31"
            autocomplete="off"
            :placeholder="handlePlaceholder"
            class="flex-1 px-3 py-2 border border-line rounded-md bg-card text-fg"
            data-testid="instagram-handle-input"
          />
        </div>
        <p
          v-if="kind === 'teams' && club"
          class="mt-1 text-xs text-fg-muted"
          data-testid="instagram-club-fallback"
        >
          <template v-if="club.instagram_handle">
            Left blank, posts use {{ club.name }}'s @{{
              club.instagram_handle
            }}.
          </template>
          <template v-else>{{ club.name }} has no handle either.</template>
        </p>
      </div>

      <div>
        <label
          :for="`ig-tags-${kind}-${entityId}`"
          class="block text-sm font-medium text-fg mb-1"
          >Hashtags</label
        >
        <input
          :id="`ig-tags-${kind}-${entityId}`"
          v-model="hashtags"
          type="text"
          autocomplete="off"
          placeholder="ifanewengland, mlsnext"
          class="w-full px-3 py-2 border border-line rounded-md bg-card text-fg"
          data-testid="instagram-hashtags-input"
        />
        <p class="mt-1 text-xs text-fg-muted">
          Comma-separated, without the #. Letters, digits and _ only.
          <template v-if="kind === 'teams' && club?.instagram_hashtags?.length">
            Added to {{ club.name }}'s:
            {{ club.instagram_hashtags.map(t => `#${t}`).join(' ') }}.
          </template>
        </p>
      </div>

      <div class="flex items-center gap-3">
        <button
          type="button"
          class="px-3 py-1.5 text-sm font-medium text-white bg-brand-600 rounded-md hover:bg-brand-700 disabled:opacity-50"
          :disabled="saving"
          data-testid="instagram-save"
          @click="save"
        >
          {{ saving ? 'Saving…' : 'Save Instagram' }}
        </button>
        <span
          v-if="saved"
          class="text-xs text-green-700 dark:text-green-400"
          data-testid="instagram-saved"
          >Saved</span
        >
      </div>
    </template>
    <p
      v-if="error"
      class="text-sm text-red-600"
      role="alert"
      data-testid="instagram-error"
    >
      {{ error }}
    </p>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';

const props = defineProps({
  kind: {
    type: String,
    required: true,
    validator: v => ['clubs', 'teams', 'tournaments', 'leagues'].includes(v),
  },
  entityId: { type: Number, required: true },
});

const authStore = useAuthStore();
const loading = ref(false);
const saving = ref(false);
const saved = ref(false);
const error = ref('');
const handle = ref('');
const hashtags = ref('');
const club = ref(null);

const hasHandle = computed(() => props.kind !== 'leagues');
const handlePlaceholder = computed(() =>
  props.kind === 'teams' ? 'blank = use the club’s' : 'ifanewengland'
);
const url = () =>
  `${getApiBaseUrl()}/api/admin/${props.kind}/${props.entityId}/instagram`;

const apply = row => {
  handle.value = row?.instagram_handle || '';
  hashtags.value = (row?.instagram_hashtags || []).join(', ');
  club.value = row?.club || null;
};

const message = err =>
  err?.message && !/^\[object/.test(err.message)
    ? err.message
    : 'Could not save the Instagram fields.';

const load = async () => {
  loading.value = true;
  error.value = '';
  saved.value = false;
  try {
    apply(await authStore.apiRequest(url()));
  } catch {
    error.value = 'Could not load the Instagram fields.';
  } finally {
    loading.value = false;
  }
};
watch(() => [props.kind, props.entityId], load, { immediate: true });

const save = async () => {
  saving.value = true;
  error.value = '';
  saved.value = false;
  const body = { instagram_hashtags: hashtags.value };
  if (hasHandle.value) body.instagram_handle = handle.value;
  try {
    apply(
      await authStore.apiRequest(url(), {
        method: 'PATCH',
        body: JSON.stringify(body),
      })
    );
    saved.value = true;
  } catch (err) {
    error.value = message(err);
  } finally {
    saving.value = false;
  }
};
</script>
