<template>
  <!-- Both teams side by side (SB-1943): table place, record, points per game
       and last 5, from the endpoint the Match Preview reads, so every screen
       shows the same form. -->
  <div class="mt-2.5 border-y border-line py-2" data-testid="motd-tape">
    <p
      v-if="headline"
      class="mb-1.5 text-xs font-bold text-accent-600 dark:text-accent-400"
      data-testid="motd-tape-headline"
    >
      {{ headline }}
    </p>
    <div class="grid grid-cols-2 gap-3">
      <div
        v-for="side in sides"
        :key="side.key"
        :class="[
          'grid min-w-0 content-start gap-[3px]',
          side.key === 'away' && 'justify-items-end text-right',
        ]"
        :data-testid="`motd-tape-${side.key}`"
      >
        <span class="text-[13px] font-bold text-fg">{{ side.name }}</span>
        <span
          v-if="side.position"
          class="text-xl/tight font-extrabold text-fg max-[401px]:text-[17px]"
          >{{ ordinal(side.position)
          }}<small class="text-xs font-semibold text-fg-muted"
            >{{ side.tableSize ? ` of ${side.tableSize}` : ''
            }}{{ side.conference ? ` · ${side.conference}` : '' }}</small
          ></span
        >
        <span v-else class="text-xl/tight font-extrabold text-fg-muted"
          >—<small class="text-xs font-semibold"> not in a table</small></span
        >
        <span
          v-if="side.record || side.ppg"
          class="whitespace-nowrap text-xs text-fg-muted"
          >{{ side.record }}{{ side.record && side.ppg ? ' · ' : ''
          }}{{ side.ppg ? `${side.ppg} pts/match` : '' }}</span
        >
        <ScoutingFormStrip
          v-if="side.form.length"
          :form="side.form"
          :align="side.key === 'away' ? 'end' : 'start'"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import ScoutingFormStrip from '@/components/match/ScoutingFormStrip.vue';
import { ordinal } from '@/utils/festCard';

const props = defineProps({
  // From `motdTape`: { home, away }.
  tape: { type: Object, required: true },
  headline: { type: String, default: '' },
  homeName: { type: String, required: true },
  awayName: { type: String, required: true },
});

const sides = computed(() => [
  { key: 'home', name: props.homeName, ...props.tape.home },
  { key: 'away', name: props.awayName, ...props.tape.away },
]);
</script>
