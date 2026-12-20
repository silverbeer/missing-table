<template>
  <AppCard data-testid="support-safety-card">
    <h3 class="mb-3 text-lg font-bold">Support &amp; Safety</h3>
    <p class="mb-4"><SupportEmailLink display-text="Contact Support" /></p>

    <div>
      <h4 class="mb-1 font-semibold">Blocked Users</h4>

      <p v-if="loading && !loaded" class="text-sm text-fg-muted">Loading…</p>
      <p
        v-else-if="loadFailed"
        class="text-sm text-danger"
        data-testid="blocked-load-error"
      >
        Couldn't load your blocked users.
        <AppButton variant="quiet" @click="load">Retry</AppButton>
      </p>
      <p
        v-else-if="blocks.length === 0"
        class="text-sm text-fg-muted"
        data-testid="blocked-empty"
      >
        People you block or report in live chat show up here.
      </p>
      <ul v-else class="divide-y divide-line" data-testid="blocked-list">
        <li
          v-for="user in blocks"
          :key="user.user_id"
          class="flex min-h-[44px] items-center justify-between gap-3"
        >
          <span class="truncate">{{ user.username || 'Unknown user' }}</span>
          <AppButton
            variant="quiet"
            :data-testid="`unblock-${user.user_id}`"
            :disabled="unblocking === user.user_id"
            @click="unblock(user)"
          >
            Unblock
          </AppButton>
        </li>
      </ul>

      <p
        v-if="actionError"
        class="text-sm text-danger"
        role="status"
        data-testid="unblock-error"
      >
        {{ actionError }}
      </p>
    </div>
  </AppCard>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCard from '@/components/ui/AppCard.vue';
import SupportEmailLink from '@/components/SupportEmailLink.vue';
import { useBlockedUsers } from '@/composables/useBlockedUsers';

// Profile → Support & Safety (SB-1324): the web counterpart of the iOS
// Profile section — support, and the people you've blocked in chat.
const {
  blocks,
  loaded,
  loading,
  error,
  load,
  unblock: unblockUser,
} = useBlockedUsers();

const loadFailed = computed(() => !loaded.value && !!error.value);
const unblocking = ref(null);
const actionError = ref('');

async function unblock(user) {
  unblocking.value = user.user_id;
  actionError.value = '';
  try {
    await unblockUser(user.user_id);
  } catch (e) {
    actionError.value = e.message || 'Could not unblock this user';
  } finally {
    unblocking.value = null;
  }
}

onMounted(load);
</script>
