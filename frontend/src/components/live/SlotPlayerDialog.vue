<template>
  <AppDialog
    :title="`Select Player for ${slotCode}`"
    max-width="max-w-[400px]"
    data-testid="slot-player-dialog"
    @close="$emit('close')"
  >
    <!-- Works with an empty squad too: a number nobody has yet becomes a squad
         entry when the lineup is saved. -->
    <form class="flex items-center gap-2" @submit.prevent="add">
      <AppInput
        v-model="number"
        type="number"
        min="1"
        max="99"
        inputmode="numeric"
        required
        placeholder="Shirt #"
        aria-label="Shirt number"
        data-testid="slot-number"
      />
      <AppButton variant="primary" type="submit" data-testid="slot-number-add"
        >Add</AppButton
      >
    </form>

    <p
      v-if="options.label"
      class="text-xs font-semibold uppercase tracking-wide text-fg-muted"
    >
      {{ options.label }}
    </p>
    <ul v-if="options.players.length" class="space-y-2">
      <li v-for="player in options.players" :key="player.id">
        <AppButton
          class="w-full"
          :data-testid="options.label ? 'slot-suggested' : 'slot-other'"
          @click="$emit('pick', player)"
        >
          <span class="flex flex-1 items-center justify-between gap-3 text-left"
            ><span>#{{ player.jersey_number }} {{ player.display_name }}</span>
            <span class="text-xs font-normal text-fg-muted">{{
              parsePositions(player.positions).join(' ')
            }}</span></span
          >
        </AppButton>
      </li>
    </ul>
    <p v-else class="text-center text-sm text-fg-muted">
      No squad players. Enter a shirt number above.
    </p>

    <template #footer>
      <AppButton
        v-if="taken"
        variant="danger"
        data-testid="slot-clear"
        @click="$emit('clear')"
        >Clear Position</AppButton
      >
      <AppButton @click="$emit('close')">Cancel</AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppInput from '@/components/ui/AppInput.vue';
import { parsePositions } from '@/constants/positions';

/** Who plays in this slot: someone from the squad, or a shirt number. */
defineProps({
  slotCode: { type: String, required: true },
  // From playersForSlot(): { label, players }
  options: { type: Object, required: true },
  // Someone is in the slot already.
  taken: { type: Boolean, default: false },
});
const emit = defineEmits(['pick', 'number', 'clear', 'close']);

const number = ref(null);
const add = () => {
  const n = Number(number.value);
  if (Number.isInteger(n) && n >= 1 && n <= 99) emit('number', n);
};
</script>
