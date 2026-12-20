<template>
  <div class="inline-flex" :data-testid="`${id}-post`">
    <AppButton :data-testid="`${id}-post-open`" @click="$emit('open')">
      <span aria-hidden="true">◎</span>
      Post to Instagram
    </AppButton>

    <AppDialog
      v-if="open"
      title="Post to Instagram Story"
      max-width="max-w-md"
      :data-testid="`${id}-sheet`"
      @close="$emit('close')"
    >
      <!-- Which card: a mode, a conference, a day. -->
      <slot />

      <p
        v-if="subject"
        class="text-center text-sm"
        :data-testid="`${id}-subject`"
      >
        {{ subject }}
      </p>

      <div
        class="mx-auto flex aspect-9/16 w-full max-w-[240px] items-center justify-center overflow-hidden rounded-lg bg-surface-alt text-center text-xs text-fg-muted"
      >
        <img
          v-if="preview.status === 'ok'"
          :src="preview.url"
          alt="The Story card as it will post"
          class="h-full w-full object-contain"
          :data-testid="`${id}-preview`"
        />
        <template v-else-if="preview.status === 'loading'">
          Drawing the card…
        </template>
        <p
          v-else-if="unavailable"
          class="px-3"
          :data-testid="`${id}-unavailable`"
        >
          {{ unavailable }}
        </p>
        <div v-else>
          <p>The card could not be drawn.</p>
          <AppButton
            variant="quiet"
            :data-testid="`${id}-retry`"
            @click="$emit('draw')"
          >
            Try again
          </AppButton>
        </div>
      </div>

      <p
        v-if="postedAt"
        class="text-center text-xs text-fg-muted"
        :data-testid="`${id}-posted`"
      >
        {{ postedPrefix }} to the Story at {{ clock(postedAt) }}.
      </p>
      <AppNotice v-if="error" :data-testid="`${id}-error`">{{
        error
      }}</AppNotice>

      <AppButton
        variant="primary"
        class="w-full"
        :data-testid="`${id}-confirm`"
        :disabled="busy || preview.status !== 'ok'"
        @click="$emit('post')"
      >
        {{ busy ? 'Posting…' : postText }}
      </AppButton>
    </AppDialog>
  </div>
</template>

<script setup>
import { clock } from '@/utils/dates';
import AppButton from '../ui/AppButton.vue';
import AppDialog from '../ui/AppDialog.vue';
import AppNotice from '../ui/AppNotice.vue';

/**
 * "Post to Instagram" on a page, and the sheet that draws the card exactly as
 * it will post before anyone can (SB-2039, shared by SB-2255). The parent
 * decides whether to show it, loads the preview and posts.
 */
defineProps({
  // Starts every test id: 'conf-day', 'conf-table'.
  id: { type: String, required: true },
  open: { type: Boolean, default: false },
  subject: { type: String, default: null },
  // fetchCardPreview's answer: { status, url }.
  preview: { type: Object, required: true },
  // Why there is nothing to draw, when the API says so.
  unavailable: { type: String, default: null },
  postedAt: { type: String, default: null },
  postedPrefix: { type: String, default: 'Last posted' },
  postText: { type: String, default: 'Post' },
  error: { type: String, default: '' },
  busy: { type: Boolean, default: false },
});
defineEmits(['open', 'close', 'draw', 'post']);
</script>
