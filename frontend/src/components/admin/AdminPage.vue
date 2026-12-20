<template>
  <section :data-testid="testid || undefined">
    <header
      v-if="title || $slots.actions"
      class="mb-5 flex flex-wrap items-start justify-between gap-3"
    >
      <div v-if="title" class="min-w-0">
        <h2 class="text-xl font-bold text-fg">{{ title }}</h2>
        <p v-if="note" class="mt-1 max-w-2xl text-sm text-fg-muted">
          {{ note }}
        </p>
      </div>
      <div
        v-if="$slots.actions"
        class="flex flex-wrap items-center gap-x-4 gap-y-2"
      >
        <slot name="actions" />
      </div>
    </header>

    <slot name="top" />

    <EmptyState v-if="loading" role="status">{{ loadingText }}</EmptyState>
    <EmptyState v-else-if="error" role="alert" :data-testid="`${testid}-error`">
      {{ error }}
      <template #actions>
        <AppButton @click="$emit('retry')">Try again</AppButton>
      </template>
    </EmptyState>
    <EmptyState
      v-else-if="empty"
      :title="emptyTitle"
      :data-testid="`${testid}-empty`"
    >
      <template v-if="emptyText" #default>{{ emptyText }}</template>
    </EmptyState>
    <slot v-else />
  </section>
</template>

<script setup>
import AppButton from '@/components/ui/AppButton.vue';
import EmptyState from '@/components/ui/EmptyState.vue';

/**
 * An admin screen (SB-2252): its name, its filters and buttons (`actions`),
 * and its list, or why there is none. The `top` slot always shows.
 */
defineProps({
  // Left out when the screen around it already has one.
  title: { type: String, default: null },
  note: { type: String, default: null },
  testid: { type: String, default: '' },
  loading: { type: Boolean, default: false },
  loadingText: { type: String, default: 'Loading…' },
  error: { type: String, default: null },
  empty: { type: Boolean, default: false },
  emptyTitle: { type: String, default: null },
  emptyText: { type: String, default: null },
});
defineEmits(['retry']);
</script>
