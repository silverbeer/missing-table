<template>
  <div data-testid="support-inbox-list">
    <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap gap-2" role="group" aria-label="Status filter">
        <AppChip
          v-for="tab in TABS"
          :key="tab.value"
          :selected="currentStatus === tab.value"
          :data-testid="`status-tab-${tab.id}`"
          @click="$emit('filter', tab.value)"
        >
          {{ tab.label }}
        </AppChip>
      </div>

      <form class="flex items-center gap-2" @submit.prevent="search">
        <div class="w-32">
          <AppInput
            v-model="searchText"
            placeholder="MT-42"
            aria-label="Jump to case"
            data-testid="support-inbox-search"
          />
        </div>
        <AppButton type="submit" data-testid="support-inbox-search-submit">
          Go
        </AppButton>
      </form>
    </div>

    <EmptyState
      v-if="loading && threads.items.length === 0"
      role="status"
      data-testid="support-inbox-loading"
    >
      Loading threads…
    </EmptyState>
    <EmptyState
      v-else-if="threads.items.length === 0"
      title="No threads in this view."
      data-testid="support-inbox-empty"
    >
      Try a different status tab.
    </EmptyState>

    <ul
      v-else
      class="divide-y divide-line overflow-hidden rounded-xl border border-line bg-card"
    >
      <li v-for="thread in threads.items" :key="thread.id">
        <button
          type="button"
          :data-testid="`thread-row-${thread.case_number}`"
          class="flex w-full items-start justify-between gap-3 px-4 py-3 text-left text-sm text-fg hover:bg-surface-alt focus-visible:outline-solid focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-brand-400"
          @click="$emit('select', thread.id)"
        >
          <span class="min-w-0 flex-1">
            <span class="mb-1 flex items-center gap-2">
              <StatusBadge :data-testid="`thread-case-${thread.case_number}`"
                >MT-{{ thread.case_number }}</StatusBadge
              >
              <StatusBadge :tone="threadStatus(thread.status).tone">{{
                threadStatus(thread.status).label
              }}</StatusBadge>
              <StatusBadge
                v-if="thread.unread_count > 0"
                tone="danger"
                :aria-label="`${thread.unread_count} unread`"
                :data-testid="`thread-unread-${thread.case_number}`"
                >{{ thread.unread_count }}</StatusBadge
              >
            </span>
            <span class="block truncate font-medium">{{
              threadParticipant(thread)
            }}</span>
            <span class="block truncate">{{
              thread.subject || '(no subject)'
            }}</span>
          </span>
          <span class="whitespace-nowrap text-xs text-fg-muted">{{
            shortTimeAgo(thread.last_message_at)
          }}</span>
        </button>
      </li>
    </ul>

    <div v-if="threads.nextCursor" class="mt-4 text-center">
      <AppButton
        data-testid="support-inbox-load-more"
        :disabled="loading"
        @click="$emit('load-more')"
      >
        {{ loading ? 'Loading…' : 'Load more' }}
      </AppButton>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import AppInput from '@/components/ui/AppInput.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import {
  caseNumber,
  shortTimeAgo,
  threadParticipant,
  threadStatus,
} from '@/utils/supportThreads';

defineProps({
  threads: { type: Object, required: true },
  loading: { type: Boolean, default: false },
  currentStatus: { type: String, required: true },
});
const emit = defineEmits(['select', 'filter', 'load-more', 'search']);

const TABS = [
  { id: 'attention', label: 'Needs attention', value: 'new,awaiting_admin' },
  { id: 'waiting-user', label: 'Waiting on user', value: 'awaiting_user' },
  { id: 'resolved', label: 'Resolved', value: 'resolved' },
  { id: 'spam', label: 'Spam', value: 'spam' },
  {
    id: 'all',
    label: 'All',
    value: 'new,awaiting_admin,awaiting_user,resolved,spam',
  },
];

const searchText = ref('');
const search = () => {
  const wanted = caseNumber(searchText.value);
  if (wanted) emit('search', wanted);
};
</script>
