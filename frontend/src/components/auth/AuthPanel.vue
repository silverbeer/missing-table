<template>
  <div class="p-6 sm:p-8">
    <div class="mb-6 border-b border-line pb-6 text-center">
      <img
        :src="isDark ? logoFullDark : logoFull"
        alt="Missing Table"
        class="mx-auto h-auto max-w-[220px]"
      />
      <p v-if="tagline" class="mt-3 text-sm font-medium text-fg-muted">
        {{ tagline }}
      </p>
      <h2 v-if="title" class="mt-4 text-xl font-bold text-fg">{{ title }}</h2>
    </div>
    <slot />
    <div
      v-if="$slots.footer"
      class="mt-5 border-t border-line pt-3 text-center text-sm text-fg-muted"
    >
      <slot name="footer" />
    </div>
  </div>
</template>

<script setup>
import { useTheme } from '@/composables/useTheme';
import logoFull from '@/assets/logo-full.png';
import logoFullDark from '@/assets/logo-full-dark.png';

/** The frame of every sign-in screen: logo, heading, form, links (SB-2249). */
defineProps({
  title: { type: String, default: null },
  tagline: { type: String, default: null },
});

const { isDark } = useTheme();
</script>
