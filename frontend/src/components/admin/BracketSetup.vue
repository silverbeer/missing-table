<template>
  <form class="mx-auto max-w-lg space-y-4" @submit.prevent="confirming = true">
    <h3 class="text-lg font-bold">Bracket Configuration</h3>
    <p class="text-sm text-fg-muted">
      {{ BRACKET.name }}: {{ BRACKET.description }}
    </p>
    <div class="grid grid-cols-2 gap-4">
      <AppField
        v-for="side in ['a', 'b']"
        :key="side"
        :label="`Division ${side.toUpperCase()}`"
        :for="`bracket-division-${side}`"
      >
        <AppSelect
          :id="`bracket-division-${side}`"
          v-model="form[side]"
          class="w-full"
          required
        >
          <option
            v-for="d in divisions"
            :key="d.id"
            :value="d.id"
            :disabled="d.id === form[side === 'a' ? 'b' : 'a']"
          >
            {{ d.name }}
          </option>
        </AppSelect>
      </AppField>
    </div>
    <AppField label="First Round Date (Quarter-finals)" for="bracket-start">
      <AppInput id="bracket-start" v-model="form.start" type="date" required />
    </AppField>
    <div class="grid items-end gap-4 sm:grid-cols-2">
      <AppField label="Upper Bracket Name (Positions 1-4)" for="bracket-upper">
        <AppInput
          id="bracket-upper"
          v-model="form.upper"
          placeholder="Gold Cup"
        />
      </AppField>
      <AppField label="Lower Bracket Name (Positions 5-8)" for="bracket-lower">
        <AppInput
          id="bracket-lower"
          v-model="form.lower"
          placeholder="Silver Cup"
        />
      </AppField>
    </div>
    <AppButton variant="primary" type="submit" :disabled="busy">{{
      busy ? 'Generating…' : 'Generate Play-off Bracket'
    }}</AppButton>
  </form>

  <ConfirmModal
    :show="confirming"
    title="Generate Play-off Bracket"
    confirm-text="Generate Bracket"
    @confirm="generate"
    @cancel="confirming = false"
  >
    <dl class="space-y-2 rounded-lg bg-surface-alt p-4 text-sm">
      <div
        v-for="[name, value] in summary"
        :key="name"
        class="grid grid-cols-2 gap-x-4"
      >
        <dt class="text-fg-muted">{{ name }}:</dt>
        <dd class="font-semibold">{{ value }}</dd>
      </div>
    </dl>
  </ConfirmModal>
</template>

<script setup>
import { computed, ref } from 'vue';
import ConfirmModal from '@/components/ConfirmModal.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { calendarDay } from '@/utils/dates';
import { dateInput } from '@/utils/matchEdit';

/** What a new play-off bracket is made from (SB-2264). Emits `generate`. */
const props = defineProps({
  divisions: { type: Array, required: true },
  busy: { type: Boolean, default: false },
});
const emit = defineEmits(['generate']);

const BRACKET = {
  name: '16-Team Dual Bracket',
  description:
    'All 16 teams compete in two parallel single-elimination brackets: positions 1-4 in upper bracket, positions 5-8 in lower bracket.',
};

const inAWeek = new Date();
inAWeek.setDate(inAWeek.getDate() + 7);
const form = ref({
  a: props.divisions[0].id,
  b: props.divisions[1].id,
  start: dateInput(inAWeek),
  upper: 'Gold Cup',
  lower: 'Silver Cup',
});
const upper = computed(() => form.value.upper || 'Gold Cup');
const lower = computed(() => form.value.lower || 'Silver Cup');

const confirming = ref(false);
const nameOf = id => props.divisions.find(d => d.id === id)?.name;
const summary = computed(() => [
  ['Division A', nameOf(form.value.a)],
  ['Division B', nameOf(form.value.b)],
  ['First Round Date', calendarDay(form.value.start)],
  ['Upper Bracket (1-4)', upper.value],
  ['Lower Bracket (5-8)', lower.value],
]);

const generate = () => {
  confirming.value = false;
  emit('generate', {
    division_a_id: form.value.a,
    division_b_id: form.value.b,
    start_date: form.value.start,
    tiers: [
      { name: upper.value, start_position: 1, end_position: 4 },
      { name: lower.value, start_position: 5, end_position: 8 },
    ],
  });
};
</script>
