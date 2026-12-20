<template>
  <!-- `relative`, or a heading only a screen reader gets widens the page. -->
  <div class="relative overflow-x-auto rounded-xl border border-line">
    <table
      class="min-w-full text-left text-sm text-fg [&_td]:px-2.5 [&_td]:py-3 [&_td]:align-top"
    >
      <thead
        class="bg-surface-alt text-xs font-semibold uppercase tracking-wide text-fg-muted"
      >
        <tr>
          <th
            v-for="column in columns"
            :key="column.label || column"
            scope="col"
            class="px-2.5 py-3"
            v-bind="column.attrs"
          >
            <span :class="column.hidden && 'sr-only'">{{
              column.label || column
            }}</span>
          </th>
        </tr>
      </thead>
      <tbody class="divide-y divide-line bg-card">
        <slot />
      </tbody>
    </table>
  </div>
</template>

<script setup>
/**
 * An admin list as a table (SB-2252). The `<tr>`s go in the slot; it scrolls
 * sideways on a phone.
 */
defineProps({
  // Headings. { label, hidden: true } is read out but not drawn; `attrs` go
  // on the heading.
  columns: { type: Array, required: true },
});
</script>
