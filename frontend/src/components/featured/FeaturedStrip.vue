<template>
  <section
    :class="[
      'relative mb-4 overflow-hidden rounded-[10px] border bg-card',
      open ? 'border-accent-400' : 'border-line',
    ]"
  >
    <div
      class="absolute inset-y-0 left-0 w-1.5 bg-accent-400"
      aria-hidden="true"
    ></div>

    <button
      type="button"
      class="group flex min-h-[44px] w-full items-center gap-3 py-2.5 pl-5 pr-3.5 text-left focus-visible:outline-solid focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-brand-400 max-[401px]:gap-2 max-[401px]:pl-4 max-[401px]:pr-3"
      :data-testid="`${name}-disclosure`"
      :aria-expanded="open"
      :aria-controls="panelId"
      @click="open = !open"
    >
      <span
        class="flex shrink-0 items-center gap-2 whitespace-nowrap text-xs font-bold uppercase tracking-[0.14em] text-accent-600 dark:text-accent-400 max-[401px]:tracking-[0.08em]"
      >
        <span class="text-[10px]" aria-hidden="true">◆</span>
        <slot name="title" />
      </span>
      <slot name="summary" />
      <span
        :class="[
          'ml-auto shrink-0 text-xs text-fg-muted transition-transform',
          open && 'rotate-180',
        ]"
        :data-testid="`${name}-chevron`"
        aria-hidden="true"
        >▾</span
      >
    </button>

    <div v-if="open" :id="panelId" :data-testid="`${name}-panel`">
      <slot />
    </div>
  </section>
</template>

<script setup>
import { useId } from 'vue';

/**
 * The featured match strip: one line with a gold edge, closed until asked.
 * Match of the Week (SB-1010) and Match of the Day (SB-1935) both use it.
 *
 * `title` is the gold heading, `summary` what follows it on the line, and the
 * default slot the panel. `name` starts the test ids.
 */
const props = defineProps({
  name: { type: String, required: true },
});
const open = defineModel('open', { type: Boolean, default: false });
const panelId = `${props.name}-panel-${useId()}`;
</script>
