<template>
  <SearchSelect
    ref="searchSelectRef"
    :model-value="modelValue"
    :options="options"
    :hidden-count="found.length - options.length"
    :resolve-option="findClub"
    :has-leading="c => !!c.logo_url"
    :placeholder="placeholder"
    :clear-label="clearLabel"
    :label="label"
    :input-id="inputId"
    :required="required"
    :disabled="disabled"
    empty-text="No clubs to choose from yet."
    testid-prefix="club-combobox"
    @update:model-value="emit('update:modelValue', $event)"
    @update:query="query = $event"
    @change="emit('change', $event)"
  >
    <template #leading="{ option }">
      <ClubLogo
        :logo-url="option.logo_url || ''"
        :name="option.name"
        size="xs"
      />
    </template>
    <template #option="{ option }">
      <span class="flex min-w-0 items-center gap-2">
        <span class="flex w-6 shrink-0 justify-center">
          <ClubLogo
            :logo-url="option.logo_url || ''"
            :name="option.name"
            size="xs"
          />
        </span>
        <span class="truncate text-sm text-fg">{{ option.name }}</span>
      </span>
    </template>
  </SearchSelect>
</template>

<script setup>
import { computed, ref } from 'vue';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import { capOptions, sameId, searchItems } from '@/utils/pickerSearch';
import SearchSelect from './SearchSelect.vue';

/**
 * The club picker (SB-964, SB-2230): search by name or city. Use it wherever
 * someone chooses a club. `clearLabel` adds a "none" row, such as "All clubs".
 */
const props = defineProps({
  modelValue: { type: [Number, String], default: null },
  clubs: { type: Array, default: () => [] },
  placeholder: { type: String, default: 'Search clubs…' },
  clearLabel: { type: String, default: '' },
  label: { type: String, default: '' },
  inputId: { type: String, default: undefined },
  required: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  maxOptions: { type: Number, default: 50 },
});

const emit = defineEmits(['update:modelValue', 'change']);

const query = ref('');
const searchSelectRef = ref(null);

const found = computed(() =>
  searchItems(props.clubs, query.value, {
    textOf: c => `${c.name ?? ''} ${c.city ?? ''}`,
  })
);
const options = computed(() =>
  capOptions(
    found.value,
    props.maxOptions,
    query.value.trim() ? null : props.modelValue
  )
);
const findClub = id => props.clubs.find(c => sameId(c.id, id)) ?? null;

defineExpose({ focus: () => searchSelectRef.value?.focus() });
</script>
