<template>
  <nav
    class="flex space-x-1 border-b border-line overflow-x-auto px-2"
    aria-label="Tabs"
  >
    <button
      v-for="tab in tabs"
      :key="tab.id"
      type="button"
      :data-testid="`tab-${tab.id}`"
      :aria-current="current === tab.id ? 'page' : undefined"
      @click="emit('select', tab.id)"
      :class="[
        current === tab.id
          ? 'border-b-2 border-brand-500 text-brand-500 dark:border-brand-300 dark:text-brand-300'
          : tab.isLive
            ? 'live-tab border-b-2 border-transparent text-danger'
            : 'text-fg-muted hover:text-fg border-b-2 border-transparent hover:border-line',
        'px-4 py-3 font-medium text-sm whitespace-nowrap transition-colors',
      ]"
    >
      <span
        v-if="tab.isLive"
        class="live-dot mr-1.5 inline-block h-2 w-2 rounded-full bg-danger"
      ></span>
      <!-- Before the label, not after: on a phone the tab strip
         scrolls and Tournaments sits half off screen, which hid a
         trailing dot (SB-1797). -->
      <span
        v-if="
          tab.id === 'match-center' &&
          current !== 'match-center' &&
          hasAnnouncement
        "
        class="mr-1.5 inline-block h-2 w-2 rounded-full bg-accent-400 align-[1px] ring-2 ring-accent-400/20"
        data-testid="tournaments-announcement-dot"
        ><span class="sr-only">New announcement</span></span
      >
      {{ tab.name }}
      <span
        v-if="tab.isBeta"
        class="ml-1.5 inline-block rounded-full border border-warning/40 bg-warning/15 px-1.5 py-px align-middle text-[10px] font-bold uppercase tracking-wide text-warning"
        data-testid="beta-badge"
        aria-label="Beta feature"
        >Beta</span
      >
      <span
        v-if="tab.id === 'admin' && attention?.total.value > 0"
        class="ml-1.5 inline-block h-2 w-2 cursor-help rounded-full bg-danger align-[1px] ring-2 ring-danger/20"
        data-testid="admin-attention-dot"
        :title="attention.tooltip.value"
        :aria-label="`Needs attention: ${attention.tooltip.value}`"
      ></span>
    </button>
  </nav>
</template>

<script setup>
/**
 * The site's tabs (SB-2249). Which ones a user gets is `utils/mainTabs.js`.
 * Not AppTabs: these are pages with addresses (`aria-current`), and carry the
 * live, news and needs-attention marks.
 */
defineProps({
  tabs: { type: Array, required: true },
  current: { type: String, required: true },
  // A tournament announcement not yet seen (SB-1797). Amber: news, not a
  // problem.
  hasAnnouncement: { type: Boolean, default: false },
  // useAdminAttentionCounts(), for an admin.
  attention: { type: Object, default: null },
});
const emit = defineEmits(['select']);
</script>

<style scoped>
.live-tab {
  animation: live-tab 2s ease-in-out infinite;
}

.live-dot {
  animation: live-dot 1s ease-in-out infinite;
}

@keyframes live-tab {
  0%,
  100% {
    background-color: rgb(var(--color-danger) / 0.1);
  }
  50% {
    background-color: rgb(var(--color-danger) / 0.2);
  }
}

@keyframes live-dot {
  50% {
    opacity: 0.5;
  }
}
</style>
