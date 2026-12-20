<template>
  <div
    class="mb-5 flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center"
  >
    <div
      v-for="row in rows"
      :key="row.label"
      class="flex flex-wrap items-center gap-2"
      role="group"
      :aria-label="row.label"
    >
      <span
        class="mr-1 text-xs font-semibold uppercase tracking-wider text-fg-muted"
        aria-hidden="true"
        >{{ row.label }}</span
      >
      <AppChip
        v-for="option in row.options"
        :key="option.id"
        :selected="option.id === row.selected"
        @click="row.pick(option.id)"
        >{{ option.name }}</AppChip
      >
    </div>

    <!-- Follow this bracket: a push at full-time for every match in it. -->
    <AppButton
      v-if="canFollow"
      :class="['sm:ml-auto', followed && 'text-success']"
      :data-testid="`${testPrefix}bracket-follow-toggle`"
      @click="follows.toggle(tournamentId, group, ageGroupId)"
      >{{
        followed ? '✓ Following — Unfollow' : '🔔 Follow this bracket'
      }}</AppButton
    >
    <span
      v-else-if="needsPush"
      class="text-xs text-fg-muted sm:ml-auto"
      :data-testid="`${testPrefix}bracket-follow-push-hint`"
    >
      🔔 Enable notifications in your profile to follow this bracket.
    </span>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import { useBracketFollows } from '@/composables/useBracketFollows';
import { usePushNotifications } from '@/composables/usePushNotifications';
import { useAuthStore } from '@/stores/auth';

/**
 * Which age group and which bracket to draw, and a way to follow it. Used by
 * the Bracket and the Tables views: a group-stage pool such as "Bracket A" is
 * only ever drawn in Tables. See `useRoundPicker`.
 */
const props = defineProps({
  tournamentId: { type: Number, required: true },
  ageGroups: { type: Array, required: true },
  groups: { type: Array, required: true },
  // Below this many age groups there is nothing to choose.
  minAgeGroups: { type: Number, default: 1 },
  testPrefix: { type: String, default: '' },
});
const ageGroupId = defineModel('ageGroupId', { type: Number, default: null });
const group = defineModel('group', { type: String, default: null });

const rows = computed(() => {
  const out = [];
  if (props.ageGroups.length >= props.minAgeGroups) {
    out.push({
      label: 'Age',
      options: props.ageGroups,
      selected: ageGroupId.value,
      pick: id => (ageGroupId.value = id),
    });
  }
  if (props.groups.length > 1) {
    out.push({
      label: 'Bracket',
      options: props.groups.map(name => ({ id: name, name })),
      selected: group.value,
      pick: name => (group.value = name),
    });
  }
  return out;
});

const follows = useBracketFollows();
const { isEnabled: pushEnabled } = usePushNotifications();
const authStore = useAuthStore();

const followable = computed(
  () =>
    authStore.isAuthenticated.value &&
    group.value != null &&
    ageGroupId.value != null
);
const canFollow = computed(() => followable.value && pushEnabled.value);
// Signed in, but push is not on yet: say how, rather than show nothing.
const needsPush = computed(() => followable.value && !pushEnabled.value);
const followed = computed(() =>
  follows.isFollowing(props.tournamentId, group.value, ageGroupId.value)
);
</script>
