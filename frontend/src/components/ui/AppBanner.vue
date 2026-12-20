<template>
  <Transition
    enter-active-class="transition duration-200"
    leave-active-class="transition duration-200"
    enter-from-class="translate-y-3 opacity-0"
    leave-to-class="translate-y-3 opacity-0"
  >
    <div
      v-if="open"
      v-bind="$attrs"
      class="fixed inset-x-3 bottom-[calc(env(safe-area-inset-bottom,0px)+12px)] z-banner mx-auto flex max-w-[480px] flex-wrap items-center gap-3 rounded-xl border border-l-4 border-line border-l-brand-400 bg-card py-3 pl-3.5 pr-12 text-sm text-fg shadow-lg"
    >
      <span class="text-xl leading-none" aria-hidden="true">{{ icon }}</span>
      <p class="min-w-40 flex-1">
        <strong class="block font-bold">{{ title }}</strong>
        <span class="text-fg-muted">{{ text }}</span>
      </p>
      <slot />
      <button
        type="button"
        class="absolute right-0.5 top-0.5 h-11 w-11 rounded-lg text-xl leading-none text-fg-muted hover:bg-surface-alt focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-brand-400"
        :aria-label="closeLabel"
        data-testid="banner-close"
        @click="$emit('close')"
      >
        ×
      </button>
    </div>
  </Transition>
</template>

<script setup>
/**
 * A bar along the bottom of the screen with one thing to do (SB-2255):
 * install the app, take the new version. The button goes in the slot.
 */
defineOptions({ inheritAttrs: false });
defineProps({
  open: { type: Boolean, default: false },
  icon: { type: String, required: true },
  title: { type: String, required: true },
  text: { type: String, required: true },
  closeLabel: { type: String, default: 'Dismiss' },
});
defineEmits(['close']);
</script>
