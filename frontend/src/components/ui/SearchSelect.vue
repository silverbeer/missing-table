<template>
  <div class="relative" @keydown.escape="onEscape">
    <div class="relative">
      <div
        v-if="showsLeading"
        class="pointer-events-none absolute inset-y-0 left-3 flex items-center"
      >
        <slot name="leading" :option="selectedOption" />
      </div>
      <input
        :id="inputId"
        ref="inputEl"
        :value="edited ? typed : displayLabel"
        type="text"
        role="combobox"
        autocomplete="off"
        autocorrect="off"
        spellcheck="false"
        aria-autocomplete="list"
        :aria-label="label || undefined"
        :aria-expanded="open"
        :aria-controls="listId"
        :aria-activedescendant="
          open && rows.length ? rowId(activeIndex) : undefined
        "
        :placeholder="clearLabel || placeholder"
        :required="required && isEmptyId(modelValue)"
        :disabled="disabled"
        :data-testid="`${testidPrefix}-input`"
        class="min-h-[44px] w-full text-ellipsis rounded-lg border border-line bg-card py-2 pr-9 text-sm text-fg hover:border-fg-muted focus:border-brand-400 focus:outline-hidden focus:ring-1 focus:ring-brand-400 disabled:cursor-not-allowed disabled:bg-surface-alt disabled:text-fg-muted"
        :class="showsLeading ? 'pl-11' : 'pl-3'"
        @focus="onFocus"
        @click="openList"
        @blur="close"
        @input="onInput"
        @keydown.down.prevent="move(1)"
        @keydown.up.prevent="move(-1)"
        @keydown.enter.prevent="onEnter"
      />
      <svg
        class="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-muted"
        fill="none"
        viewBox="0 0 20 20"
        stroke="currentColor"
        stroke-width="1.5"
        aria-hidden="true"
      >
        <path stroke-linecap="round" stroke-linejoin="round" d="m6 8 4 4 4-4" />
      </svg>
    </div>

    <!-- Rows follow mousemove, not mouseenter: a list scrolling under a still
         mouse must not move the highlight that Enter picks. -->
    <!-- mousedown.prevent keeps the focus in the input, so scrolling or
         tapping the list is not a blur. -->
    <div
      v-if="open"
      ref="popupEl"
      class="absolute z-20 mt-1 w-full overflow-hidden rounded-lg border border-line bg-card shadow-lg"
      @mousedown.prevent
    >
      <ul
        v-show="rows.length"
        :id="listId"
        ref="listEl"
        role="listbox"
        :aria-label="label || placeholder || undefined"
        :data-testid="`${testidPrefix}-list`"
        class="relative max-h-64 overflow-auto"
      >
        <li
          v-for="(row, i) in rows"
          :id="rowId(i)"
          :key="row.key"
          role="option"
          :aria-selected="i === activeIndex"
          :data-testid="`${testidPrefix}-${row.testid}`"
          class="flex min-h-[44px] cursor-pointer items-center justify-between gap-2 px-3 py-2"
          :class="
            i === activeIndex
              ? 'bg-brand-50 dark:bg-brand-500/15'
              : 'hover:bg-line/40'
          "
          @mousedown.prevent="choose(row)"
          @mousemove="activeIndex = i"
        >
          <span v-if="row.clear" class="text-sm text-fg-muted">{{
            clearLabel
          }}</span>
          <slot v-else name="option" :option="row.option">
            <span class="truncate text-sm text-fg">{{
              getOptionLabel(row.option)
            }}</span>
          </slot>
        </li>
      </ul>
      <p
        v-if="!options.length"
        role="status"
        class="px-3 py-3 text-sm text-fg-muted"
        :data-testid="`${testidPrefix}-empty`"
      >
        {{ search.trim() ? `No match for “${search.trim()}”` : emptyText }}
      </p>
      <p
        v-else-if="hiddenCount > 0"
        class="border-t border-line px-3 py-2 text-xs text-fg-muted"
        :data-testid="`${testidPrefix}-more`"
      >
        {{ hiddenCount }} more. Keep typing to narrow the list.
      </p>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue';
import { isEmptyId, sameId } from '@/utils/pickerSearch';

/**
 * The shell behind ClubCombobox and TeamCombobox (SB-964, SB-2230). It owns the
 * typed text, the open list and the keyboard. The parent passes options it has
 * already searched and capped, so no club or team rules live here.
 *
 * Typing never changes the choice by itself. Leaving the field or pressing
 * Escape puts the chosen name back, so what is on screen is always what will be
 * saved. Emptying the field clears the choice.
 */
const props = defineProps({
  // The selected id. null, undefined and '' all mean nothing is chosen;
  // clearing emits null.
  modelValue: { type: [Number, String], default: null },
  options: { type: Array, default: () => [] },
  getOptionId: { type: Function, default: o => o.id },
  getOptionLabel: { type: Function, default: o => o.name },
  // Lets TeamCombobox tell its "create new" row from an ordinary one.
  getOptionTestId: { type: Function, default: () => 'option' },
  // Whether the #leading slot has anything to show for an option (a crest).
  hasLeading: { type: Function, default: () => false },
  // Finds the selected option in the parent's full list, because `options` is
  // searched and capped and may not contain it.
  resolveOption: { type: Function, default: null },
  // Shown while nothing is selected, such as the name of a team to be created.
  pendingLabel: { type: String, default: '' },
  // Adds a first row that chooses nothing, such as "All clubs" or "No team".
  clearLabel: { type: String, default: '' },
  // How many matches the parent left out of `options`.
  hiddenCount: { type: Number, default: 0 },
  emptyText: { type: String, default: 'Nothing to choose from yet.' },
  placeholder: { type: String, default: '' },
  // Accessible name, for when there is no <label for>.
  label: { type: String, default: '' },
  inputId: { type: String, default: undefined },
  required: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  // Test ids: `${testidPrefix}-input/-list/-option/-clear/-empty/-more`.
  testidPrefix: { type: String, required: true },
});

// `change` fires only when the choice really changed, and after the model.
const emit = defineEmits(['update:modelValue', 'update:query', 'change']);

const typed = ref('');
const edited = ref(false);
const open = ref(false);
const activeIndex = ref(0);
const inputEl = ref(null);
const listEl = ref(null);
const popupEl = ref(null);
const listId = `search-select-${Math.random().toString(36).slice(2, 9)}`;
const rowId = i => `${listId}-${i}`;

const selectedOption = computed(() => {
  // Read here so a new list is looked up again even when the option is found
  // elsewhere: its label can change while its id does not (SB-964).
  const options = props.options;
  if (isEmptyId(props.modelValue)) return null;
  return (
    props.resolveOption?.(props.modelValue) ??
    options.find(o => sameId(props.getOptionId(o), props.modelValue)) ??
    null
  );
});

const showsLeading = computed(
  () =>
    !edited.value &&
    !!selectedOption.value &&
    props.hasLeading(selectedOption.value)
);

const displayLabel = computed(() =>
  selectedOption.value
    ? props.getOptionLabel(selectedOption.value)
    : isEmptyId(props.modelValue)
      ? props.pendingLabel
      : ''
);

// Opening a field that holds a choice shows the whole list, not a search for
// the name already in it.
const search = computed(() => (edited.value ? typed.value : ''));
watch(search, value => emit('update:query', value));

const rows = computed(() => {
  const list = props.options.map(option => ({
    option,
    key: props.getOptionId(option),
    testid: props.getOptionTestId(option),
  }));
  if (props.clearLabel && !search.value.trim()) {
    list.unshift({ clear: true, key: '__clear__', testid: 'clear' });
  }
  return list;
});

watch(rows, list => {
  if (activeIndex.value >= list.length) activeIndex.value = 0;
});

const showActiveRow = async () => {
  await nextTick();
  const list = listEl.value;
  const row = list?.children[activeIndex.value];
  if (!row) return;
  const bottom = row.offsetTop + row.offsetHeight;
  if (row.offsetTop < list.scrollTop) list.scrollTop = row.offsetTop;
  else if (bottom > list.scrollTop + list.clientHeight) {
    list.scrollTop = bottom - list.clientHeight;
  }
};

const openList = () => {
  if (open.value || props.disabled) return;
  open.value = true;
  const at = rows.value.findIndex(
    r => !r.clear && sameId(props.getOptionId(r.option), props.modelValue)
  );
  activeIndex.value = Math.max(at, 0);
  showActiveRow();
  // Near the bottom of a pop-up or the page, the list would open out of sight.
  nextTick(() => popupEl.value?.scrollIntoView?.({ block: 'nearest' }));
};

const onFocus = () => {
  openList();
  // The first key typed replaces the name instead of adding to it.
  inputEl.value?.select();
};

const commit = id => {
  const changed = isEmptyId(id)
    ? !isEmptyId(props.modelValue)
    : !sameId(id, props.modelValue);
  emit('update:modelValue', id);
  if (changed) emit('change', id);
};

const onInput = event => {
  typed.value = event.target.value;
  edited.value = true;
  open.value = true;
  activeIndex.value = 0;
  const hadChoice = !isEmptyId(props.modelValue) || props.pendingLabel;
  if (!typed.value && hadChoice) commit(null);
};

const move = delta => {
  if (!open.value) return openList();
  const n = rows.value.length;
  if (!n) return;
  activeIndex.value = (activeIndex.value + delta + n) % n;
  showActiveRow();
};

const close = () => {
  open.value = false;
  edited.value = false;
  typed.value = '';
};

const choose = row => {
  if (!row) return;
  commit(row.clear ? null : props.getOptionId(row.option));
  close();
};

const onEnter = () =>
  open.value ? choose(rows.value[activeIndex.value]) : openList();

// Escape closes the list first. A second one is the surrounding pop-up's.
const onEscape = event => {
  if (!open.value) return;
  event.stopPropagation();
  close();
};

defineExpose({ focus: () => inputEl.value?.focus() });
</script>
