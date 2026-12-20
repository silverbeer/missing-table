<template>
  <!-- `dark`: the same dark pill in both themes, so it stands off the page. -->
  <Transition
    enter-active-class="transition duration-200"
    leave-active-class="transition duration-200"
    enter-from-class="-translate-y-2 opacity-0"
    leave-to-class="-translate-y-2 opacity-0"
  >
    <div
      v-if="!isOnline"
      class="dark pointer-events-none fixed inset-x-3 top-[calc(env(safe-area-inset-top,0px)+8px)] z-toast mx-auto flex w-fit items-center gap-2 rounded-full border border-line bg-card px-3.5 py-2 text-sm text-fg shadow-lg"
      role="status"
      aria-live="polite"
    >
      <span
        class="h-2 w-2 shrink-0 rounded-full bg-warning"
        aria-hidden="true"
      ></span>
      <span><strong>Offline</strong> — showing last-loaded data</span>
    </div>
  </Transition>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue';

const isOnline = ref(true);

function update() {
  if (typeof navigator === 'undefined') return;
  isOnline.value = navigator.onLine;
}

function handleOnline() {
  isOnline.value = true;
}

function handleOffline() {
  isOnline.value = false;
}

onMounted(() => {
  update();
  window.addEventListener('online', handleOnline);
  window.addEventListener('offline', handleOffline);
});

onBeforeUnmount(() => {
  window.removeEventListener('online', handleOnline);
  window.removeEventListener('offline', handleOffline);
});
</script>
