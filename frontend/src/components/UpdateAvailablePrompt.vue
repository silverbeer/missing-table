<template>
  <AppBanner
    :open="needsRefresh"
    icon="✨"
    title="A new version of MT is ready."
    text="Reload to get the latest."
    close-label="Dismiss update banner"
    role="dialog"
    aria-label="App update available"
    @close="dismiss"
  >
    <AppButton variant="primary" @click="onReload">Reload</AppButton>
  </AppBanner>
</template>

<script setup>
import { ref, watch } from 'vue';
import { usePwaUpdate } from '../composables/usePwaUpdate';
import AppBanner from './ui/AppBanner.vue';
import AppButton from './ui/AppButton.vue';

const { needsRefresh: rawNeedsRefresh, reload } = usePwaUpdate();

// Local ref so the user can dismiss; if a *newer* version comes in later,
// rawNeedsRefresh fires again and we re-show.
const dismissed = ref(false);
const needsRefresh = ref(false);

watch(
  rawNeedsRefresh,
  newVal => {
    if (newVal) {
      dismissed.value = false;
      needsRefresh.value = true;
    } else {
      needsRefresh.value = false;
    }
  },
  { immediate: true }
);

function dismiss() {
  needsRefresh.value = false;
  dismissed.value = true;
}

function onReload() {
  // Defer the visible state flip slightly so the banner doesn't snap-disappear
  // before the page actually reloads.
  needsRefresh.value = false;
  reload();
}
</script>
