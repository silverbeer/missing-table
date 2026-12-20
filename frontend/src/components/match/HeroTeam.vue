<template>
  <div
    :class="[
      'flex flex-col items-center gap-2 sm:gap-5 text-center min-w-0',
      side === 'home'
        ? 'sm:flex-row sm:text-left'
        : 'sm:flex-row-reverse sm:text-right',
    ]"
  >
    <div
      class="w-16 h-16 sm:w-24 sm:h-24 rounded-full flex items-center justify-center bg-card overflow-hidden border-2 shrink-0"
      :style="{ borderColor: club?.primary_color || FALLBACK[side] }"
    >
      <img
        v-if="club?.logo_url"
        :src="club.logo_url"
        :alt="`${name} logo`"
        class="w-12 h-12 sm:w-20 sm:h-20 object-contain"
      />
      <div v-else class="text-lg sm:text-2xl font-bold text-fg-muted">
        {{ initials }}
      </div>
    </div>
    <div class="min-w-0">
      <h2
        class="text-base sm:text-2xl font-extrabold text-fg leading-tight wrap-break-word"
      >
        {{ name }}
      </h2>
      <span
        class="text-[11px] font-bold text-fg-muted uppercase tracking-wider"
        >{{ side === 'home' ? 'Home' : 'Away' }}</span
      >
      <!-- SB-1921: follow this squad for alerts. Left out of the copied
           scoreboard image. -->
      <div
        v-if="teamId"
        :class="[
          'mt-2 flex justify-center',
          side === 'home' ? 'sm:justify-start' : 'sm:justify-end',
        ]"
        data-html2canvas-ignore="true"
        :data-testid="`${side}-follow`"
      >
        <FollowButton
          :team-id="teamId"
          :team-name="name"
          :age-group-id="match.age_group_id || null"
          variant="surface"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import FollowButton from '../notifications/FollowButton.vue';

/** One team at the top of a match page (SB-2247), ringed in its club colour. */
const props = defineProps({
  match: { type: Object, required: true },
  side: { type: String, required: true },
});

// For a club that has not set its colours.
const FALLBACK = {
  home: 'var(--color-brand-400)',
  away: 'rgb(var(--color-danger))',
};

const teamId = computed(() => props.match[`${props.side}_team_id`]);
const name = computed(() => props.match[`${props.side}_team_name`]);
const club = computed(() => props.match[`${props.side}_team_club`]);
const initials = computed(
  () =>
    name.value
      ?.split(' ')
      .map(word => word[0])
      .join('')
      .substring(0, 3)
      .toUpperCase() || '?'
);
</script>
