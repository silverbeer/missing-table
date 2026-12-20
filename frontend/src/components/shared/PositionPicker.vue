<template>
  <div>
    <!-- Selected positions, in priority order -->
    <div v-if="selected.length > 0" class="flex flex-wrap gap-1 mb-2">
      <span
        v-for="(code, index) in selected"
        :key="code"
        class="inline-flex items-center gap-1 px-2 py-0.5 rounded-sm text-xs font-semibold bg-surface-alt border border-line"
      >
        {{ code }}
        <span v-if="index === 0" class="text-fg-muted">Primary</span>
        <button
          type="button"
          class="-my-1 px-2 py-1 text-base leading-none text-fg-muted hover:text-fg"
          :aria-label="`Remove ${code}`"
          @click="toggle(code)"
        >
          &times;
        </button>
      </span>
    </div>
    <p v-else class="text-xs text-fg-muted mb-2">
      No positions selected. First pick becomes the primary position.
    </p>

    <!-- Grouped picker -->
    <div class="space-y-2">
      <div v-for="(codes, group) in positionGroups" :key="group">
        <div class="text-xs font-semibold text-fg-muted uppercase mb-1">
          {{ groupNames[group] }}
        </div>
        <div class="flex flex-wrap gap-1.5">
          <AppChip
            v-for="code in codes"
            :key="code"
            :selected="selected.includes(code)"
            @click="toggle(code)"
          >
            {{ code }}
          </AppChip>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, watch } from 'vue';
import AppChip from '../ui/AppChip.vue';
import {
  GROUP_NAMES,
  POSITION_GROUPS,
  parsePositions,
} from '@/constants/positions';

export default {
  name: 'PositionPicker',
  components: { AppChip },
  props: {
    // Ordered array of position codes; index 0 = primary. A JSON string is
    // tolerated (user_profiles.positions is a TEXT column) and parsed.
    modelValue: {
      type: [Array, String],
      default: () => [],
    },
  },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    // Internal copy so rapid toggles don't read a stale prop (the parent's
    // v-model update lands asynchronously). parsePositions normalizes stale
    // data on the way in: JSON strings from user_profiles and legacy codes
    // (LCB -> CB) that predate the taxonomy migration.
    const selected = ref(parsePositions(props.modelValue));
    watch(
      () => props.modelValue,
      value => {
        const parsed = parsePositions(value);
        if (JSON.stringify(parsed) !== JSON.stringify(selected.value)) {
          selected.value = parsed;
        }
      }
    );

    const toggle = code => {
      selected.value = selected.value.includes(code)
        ? selected.value.filter(c => c !== code)
        : [...selected.value, code];
      emit('update:modelValue', [...selected.value]);
    };

    return {
      positionGroups: POSITION_GROUPS,
      groupNames: GROUP_NAMES,
      selected,
      toggle,
    };
  },
};
</script>
