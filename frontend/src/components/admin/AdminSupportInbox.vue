<template>
  <div data-testid="admin-support-inbox">
    <div class="mb-5 flex items-start justify-between gap-3">
      <h2 class="text-xl font-bold text-fg">Support Inbox</h2>
      <StatusBadge
        v-if="unreadCount > 0"
        tone="danger"
        data-testid="support-inbox-unread-badge"
        >{{ unreadCount }} unread</StatusBadge
      >
    </div>

    <AppNotice v-if="error" class="mb-4">{{ error }}</AppNotice>

    <SupportThreadView
      v-if="activeThread"
      :thread="activeThread"
      :sending="sending"
      @back="closeThread"
      @reply="onReply"
      @set-status="onSetStatus"
      @mark-all-read="onMarkAllRead"
    />
    <SupportInboxList
      v-else
      :threads="threads"
      :loading="loading"
      :current-status="currentStatus"
      @select="openThread"
      @filter="onFilter"
      @load-more="onLoadMore"
      @search="onSearch"
    />
  </div>
</template>

<script setup>
import { onMounted, onBeforeUnmount } from 'vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { useSupportInbox } from '@/composables/useSupportInbox';
import SupportInboxList from './SupportInboxList.vue';
import SupportThreadView from './SupportThreadView.vue';

const {
  threads,
  activeThread,
  unreadCount,
  loading,
  sending,
  error,
  currentStatus,
  loadThreads,
  openThread,
  closeThread,
  sendReply,
  setStatus,
  markAllRead,
  startPolling,
  stopPolling,
} = useSupportInbox();

const onFilter = status => {
  loadThreads({ status });
};

const onLoadMore = () => {
  if (threads.value.nextCursor) {
    loadThreads({ cursor: threads.value.nextCursor });
  }
};

const onSearch = mtN => {
  openThread(mtN);
};

const onReply = async body => {
  try {
    await sendReply(body);
  } catch {
    // Error already set on composable; nothing to do here.
  }
};

const onSetStatus = status => {
  setStatus(status);
};

const onMarkAllRead = () => {
  markAllRead();
};

onMounted(() => {
  loadThreads();
  startPolling();
});

onBeforeUnmount(() => {
  stopPolling();
});
</script>
