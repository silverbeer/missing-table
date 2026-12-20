<template>
  <AdminPage
    title="Cache Management"
    testid="admin-cache"
    :loading="loading && !stats"
    loading-text="Loading cache stats..."
    :error="error"
    :empty="!stats?.enabled"
    :empty-title="stats?.message || 'Cache is disabled'"
    @retry="load"
  >
    <template #actions>
      <AppButton :disabled="loading" @click="load">{{
        loading ? 'Loading...' : 'Refresh'
      }}</AppButton>
    </template>

    <AppCard class="mb-5 flex flex-wrap items-center justify-between gap-3">
      <p class="text-fg-muted">
        <strong class="text-2xl text-fg">{{ stats.total_keys }}</strong>
        total cached items
      </p>
      <AppButton
        variant="danger"
        :disabled="clearing || stats.total_keys === 0"
        @click="clearAll"
        >{{ clearing ? 'Clearing...' : 'Clear All Cache' }}</AppButton
      >
    </AppCard>

    <EmptyState v-if="!groups.length" title="Cache is empty" />
    <div v-else class="space-y-4">
      <section
        v-for="[type, group] in groups"
        :key="type"
        class="overflow-hidden rounded-xl border border-line"
      >
        <header
          class="flex items-center justify-between gap-3 border-b border-line bg-surface-alt px-4 py-1"
        >
          <h3 class="font-semibold capitalize text-fg">
            <span class="mr-1" aria-hidden="true">{{
              ICONS[type] || '📦'
            }}</span>
            {{ type }}
            <StatusBadge class="normal-case"
              >{{ group.count }} items</StatusBadge
            >
          </h3>
          <AppButton
            variant="quiet"
            :disabled="clearing"
            :aria-label="`Clear ${type}`"
            @click="clear(type)"
            >Clear</AppButton
          >
        </header>
        <ul
          class="max-h-40 overflow-y-auto bg-card px-4 py-2 font-mono text-xs text-fg-muted"
        >
          <li
            v-for="key in group.keys.slice(0, SHOWN)"
            :key="key"
            class="truncate py-0.5"
            :title="key"
          >
            {{ key }}
          </li>
          <li v-if="group.keys.length > SHOWN" class="py-1 font-sans">
            ... and {{ group.keys.length - SHOWN }} more
          </li>
        </ul>
      </section>
    </div>
  </AdminPage>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCard from '@/components/ui/AppCard.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { ask, tell } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import AdminPage from './AdminPage.vue';

const SHOWN = 10;
const ICONS = {
  playoffs: '🏆',
  matches: '⚽',
  players: '👤',
  clubs: '🏢',
  teams: '👥',
  standings: '📊',
  roster: '📋',
};

const authStore = useAuthStore();
const url = `${getApiBaseUrl()}/api/admin/cache`;
const stats = ref(null);
const loading = ref(false);
const clearing = ref(false);
const error = ref(null);
const groups = computed(() => Object.entries(stats.value?.groups || {}));

const load = async () => {
  loading.value = true;
  error.value = null;
  try {
    stats.value = await authStore.apiRequest(url);
  } catch (err) {
    error.value = err.message || 'Failed to fetch cache stats';
  } finally {
    loading.value = false;
  }
};

const clear = async type => {
  clearing.value = true;
  try {
    const { deleted } = await authStore.apiRequest(
      type ? `${url}/${type}` : url,
      { method: 'DELETE' }
    );
    tell(`Cleared ${deleted} ${type ? `${type} ` : ''}cache entries`);
    await load();
  } catch (err) {
    tell(err.message || 'Failed to clear cache', 'danger');
  } finally {
    clearing.value = false;
  }
};

const clearAll = async () => {
  if (
    await ask({
      title: 'Clear ALL cache?',
      message: 'Pages load more slowly until it fills up again.',
      confirmText: 'Clear All Cache',
      danger: true,
    })
  )
    await clear();
};

onMounted(load);
</script>
