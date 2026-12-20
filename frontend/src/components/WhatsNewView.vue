<template>
  <ModalOverlay
    label="What's New"
    close-label="Close what's new"
    max-width="max-w-2xl"
    @close="$emit('close')"
  >
    <div class="p-5 sm:p-7">
      <h2 class="text-xl font-bold text-fg mb-1">✨ What's New</h2>
      <p class="text-sm text-fg-muted mb-5">
        New features and improvements in Missing Table.
      </p>

      <AppNotice v-if="error">
        Couldn't load the changelog. Try again in a moment.
      </AppNotice>
      <p v-else-if="loaded && !releases.length" class="text-sm text-fg-muted">
        No release notes yet — check back after the next update.
      </p>

      <div
        v-for="r in releases"
        :key="r.version"
        class="changelog-release"
        :data-testid="`changelog-release-${r.version}`"
      >
        <div class="flex items-baseline gap-2 flex-wrap">
          <h3 class="text-base font-semibold text-fg">
            {{ r.version }}
          </h3>
          <span v-if="r.title" class="text-sm text-fg-muted">{{
            r.title
          }}</span>
          <StatusBadge
            v-if="isNew(r.version)"
            tone="success"
            data-testid="changelog-new-chip"
            >New</StatusBadge
          >
        </div>
        <!-- Content is repo-authored (trusted); rendered from CHANGELOG.md -->
        <!-- eslint-disable-next-line vue/no-v-html -->
        <div class="changelog-body prose-sm" v-html="r.bodyHtml"></div>
      </div>
    </div>
  </ModalOverlay>
</template>

<script setup>
import { onMounted } from 'vue';
import { useChangelog } from '../composables/useChangelog';
import AppNotice from './ui/AppNotice.vue';
import ModalOverlay from './ui/ModalOverlay.vue';
import StatusBadge from './ui/StatusBadge.vue';

defineEmits(['close']);

const { releases, loaded, error, load, isNew, markAllSeen } = useChangelog();

onMounted(async () => {
  await load();
  // Opening the page counts as seeing the latest release.
  markAllSeen();
});
</script>

<style scoped>
.changelog-release {
  padding: 14px 0;
  border-top: 1px solid rgb(var(--color-line));
}
.changelog-release:first-of-type {
  border-top: none;
}
.changelog-body {
  margin-top: 6px;
  font-size: 14px;
  color: rgb(var(--color-fg));
  line-height: 1.5;
}
/* Lightweight markdown styling (no prose plugin dependency) */
.changelog-body :deep(h3) {
  font-size: 14px;
  font-weight: 700;
  margin: 12px 0 4px;
  color: rgb(var(--color-fg));
}
.changelog-body :deep(ul) {
  list-style: disc;
  padding-left: 20px;
  margin: 6px 0;
}
.changelog-body :deep(li) {
  margin: 3px 0;
}
.changelog-body :deep(a) {
  color: var(--color-brand-600);
  text-decoration: underline;
}
:global(.dark .changelog-body a) {
  color: var(--color-brand-200);
}
.changelog-body :deep(code) {
  background: rgb(var(--color-surface-alt));
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 12px;
}
.changelog-body :deep(strong) {
  font-weight: 600;
  color: rgb(var(--color-fg));
}
</style>
