<template>
  <component
    :is="href ? 'a' : 'button'"
    :href="href || undefined"
    :type="href ? undefined : 'button'"
    :class="[BASE, VARIANTS[variant]]"
  >
    <slot />
  </component>
</template>

<script setup>
/**
 * The button (SB-2225). One `primary` per view; `secondary` for everything
 * beside it; `quiet` for a small aside such as "Try again"; `danger` only for
 * what cannot be undone. On a page in a club's colours (useClubKit) `primary`
 * takes them. With `href` it is a link that looks like a button.
 *
 * `type`, `disabled`, `data-testid` and listeners pass straight through. A form
 * needs `type="submit"`: the default never submits by accident.
 */
const BASE =
  'inline-flex min-h-[44px] items-center justify-center gap-2 rounded-lg text-sm font-semibold no-underline transition-colors disabled:cursor-not-allowed disabled:opacity-60 ' +
  'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-400';
const VARIANTS = {
  primary:
    'border border-[color:var(--club-trim,transparent)] px-4 text-[color:var(--club-ink,white)] ' +
    'bg-[color:var(--club-fill,theme(colors.brand.500))] hover:bg-[color:var(--club-fill,theme(colors.brand.600))] hover:shadow-md ' +
    'dark:bg-[color:var(--club-fill,theme(colors.brand.400))] dark:hover:bg-[color:var(--club-fill,theme(colors.brand.500))]',
  secondary: 'border border-line bg-card px-4 text-fg hover:bg-surface-alt',
  quiet: 'px-2 text-fg underline hover:no-underline',
  danger: 'bg-danger-solid px-4 text-white hover:bg-danger-solid/90',
};

defineProps({
  variant: {
    type: String,
    default: 'secondary',
    validator: v => ['primary', 'secondary', 'quiet', 'danger'].includes(v),
  },
  href: { type: String, default: null },
});
</script>
