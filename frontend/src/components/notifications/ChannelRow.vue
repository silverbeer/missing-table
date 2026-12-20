<template>
  <li
    class="rounded-lg border border-line bg-card p-4"
    :data-testid="`channel-${channel.id}`"
  >
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div class="min-w-0">
        <p class="font-semibold text-fg wrap-anywhere">{{ name }}</p>
        <p class="text-xs text-fg-muted">
          {{ platform?.icon }} {{ platform?.label || channel.platform }} ·
          {{ channel.audience === 'players' ? 'Players' : 'Fans' }} · ends in
          {{ channel.hint }}
        </p>
      </div>
      <div class="flex gap-2">
        <span
          v-if="!channel.enabled"
          :class="[PILL, 'bg-warning/15 text-warning']"
          :data-testid="`paused-${channel.id}`"
        >
          Paused
        </span>
        <span
          v-if="channel.post_as_threads"
          :class="[PILL, 'bg-surface-alt text-fg-muted']"
          :data-testid="`threads-${channel.id}`"
        >
          Match threads
        </span>
      </div>
    </div>

    <dl
      class="mt-3 grid grid-cols-[max-content_1fr] gap-x-3 gap-y-1 text-[13px] text-fg [&_dd]:min-w-0 [&_dd]:wrap-anywhere [&_dt]:text-fg-muted"
    >
      <dt>Posts</dt>
      <dd :data-testid="`events-${channel.id}`">
        {{ eventsSummary(channel.event_types, eventTypes) }}
      </dd>
      <dt>Invite link</dt>
      <dd :data-testid="`invite-${channel.id}`">
        <a
          v-if="channel.invite_url"
          :href="channel.invite_url"
          target="_blank"
          rel="noopener noreferrer"
          class="underline hover:no-underline"
          >{{ channel.invite_url }}</a
        >
        <span v-else class="text-warning">
          None yet. People can't join from Missing Table until you add one.
        </span>
      </dd>
      <dt>Last post</dt>
      <dd
        :data-testid="`delivery-${channel.id}`"
        :class="{
          'text-warning': channel.last_delivery?.status === 'failed',
        }"
      >
        {{ deliverySummary(channel) }}
      </dd>
    </dl>

    <!-- The form, while this channel is being edited. -->
    <slot>
      <div class="mt-3 flex flex-wrap items-center gap-2">
        <AppCheck
          :model-value="channel.enabled"
          class="mr-2"
          :disabled="busy"
          :data-testid="`toggle-${channel.id}`"
          @update:model-value="$emit('toggle', $event)"
        >
          Enabled
        </AppCheck>
        <AppButton
          :disabled="busy || !channel.enabled"
          :data-testid="`test-${channel.id}`"
          @click="$emit('test')"
        >
          Send test
        </AppButton>
        <AppButton
          :disabled="busy"
          :data-testid="`edit-${channel.id}`"
          @click="$emit('edit')"
        >
          Edit
        </AppButton>
        <AppButton
          :disabled="busy"
          :data-testid="`remove-${channel.id}`"
          @click="$emit('remove')"
        >
          Remove
        </AppButton>
      </div>
    </slot>
  </li>
</template>

<script setup>
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import { deliverySummary, eventsSummary } from '@/utils/channelText';

/** One chat channel as its manager sees it (SB-1605). */
const PILL = 'rounded-full px-2 py-0.5 text-xs font-semibold';

defineProps({
  channel: { type: Object, required: true },
  name: { type: String, required: true },
  // Its entry in the platform registry; undefined for one no longer offered.
  platform: { type: Object, default: undefined },
  eventTypes: { type: Array, required: true },
  busy: { type: Boolean, default: false },
});
defineEmits(['toggle', 'test', 'edit', 'remove']);
</script>
