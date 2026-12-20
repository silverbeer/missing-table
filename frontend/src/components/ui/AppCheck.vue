<template>
  <label
    :class="[
      'inline-flex min-h-[44px] cursor-pointer items-center gap-2.5 text-sm text-fg has-disabled:cursor-not-allowed',
      $attrs.class,
    ]"
  >
    <input
      v-bind="{ ...$attrs, class: null }"
      v-model="model"
      :type="type"
      :value="value"
      :class="[
        'h-5 w-5 shrink-0 cursor-pointer border-fg-muted bg-card text-brand-500 checked:bg-brand-500 focus:ring-brand-400 disabled:cursor-not-allowed disabled:opacity-50',
        type === 'checkbox' && 'rounded',
      ]"
    />
    <span><slot /></span>
  </label>
</template>

<script setup>
/**
 * A tick box with its words beside it, or a radio with `type="radio"`
 * (SB-2251). Takes v-model the way a plain one does: a boolean, or a list with
 * `value`. `disabled`, `data-testid` and the rest go on the box.
 */
defineOptions({ inheritAttrs: false });
defineProps({
  type: {
    type: String,
    default: 'checkbox',
    validator: v => ['checkbox', 'radio'].includes(v),
  },
  value: { type: [String, Number, Boolean], default: undefined },
});
const model = defineModel({ type: [Boolean, String, Number, Array] });
</script>
