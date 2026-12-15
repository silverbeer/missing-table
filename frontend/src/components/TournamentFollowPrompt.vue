<template>
  <!--
    Follow your team (SB-1921). On a large tournament (the Fest) most parents
    come for one team, so the page asks them to follow it.
    - A team is selected: that squad's Follow button.
    - No team, and the viewer follows nobody yet: a nudge to search for
      their team. Dismissible per tournament; it does not come back.
    - No team, and they already follow teams: nothing — they know how.
    Both carry a link to the notification settings in Profile.
  -->
  <section
    v-if="mode"
    class="mb-3 rounded-xl border border-line bg-card px-4 py-3"
    :data-mode="mode"
    data-testid="tournament-follow-prompt"
  >
    <!-- Stacked, not one wrapping row: on a phone the row broke into a bell
         column, squeezed copy and a ragged action line (SB-1922). -->
    <div class="flex items-start gap-2">
      <svg
        class="w-5 h-5 mt-px shrink-0 text-brand-600 dark:text-brand-300"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
        <path d="M13.73 21a2 2 0 0 1-3.46 0" />
      </svg>
      <p
        class="m-0 flex-1 min-w-0 text-sm font-bold text-fg"
        data-testid="follow-prompt-title"
      >
        <template v-if="mode === 'team'">Follow {{ teamLabel }}</template>
        <template v-else>Follow your team</template>
      </p>
      <button
        v-if="mode === 'nudge'"
        type="button"
        class="w-11 h-11 -my-3 -mr-3 inline-flex items-center justify-center rounded-full text-fg-muted hover:text-fg"
        aria-label="Dismiss"
        data-testid="follow-prompt-dismiss"
        @click="dismiss"
      >
        <span aria-hidden="true" class="text-lg leading-none">×</span>
      </button>
    </div>
    <p class="m-0 mt-1 text-xs text-fg-muted">
      Get the final score the moment it's in, plus kick-off and goals when the
      match is live-scored.
      <template v-if="mode === 'nudge'">
        Search for your team, then tap Follow.
      </template>
    </p>
    <div class="mt-2 flex flex-wrap items-start gap-x-4 gap-y-1">
      <FollowButton
        v-if="mode === 'team'"
        :team-id="team.team_id"
        :team-name="team.name"
        :age-group-id="ageGroupId"
        variant="surface"
      />
      <button
        type="button"
        class="min-h-11 inline-flex items-center text-xs font-semibold text-brand-700 dark:text-brand-300 underline underline-offset-2 hover:no-underline"
        data-testid="follow-prompt-settings"
        @click="openNotificationSettings"
      >
        Notification settings
      </button>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import FollowButton from './notifications/FollowButton.vue';
import { useTeamFollows } from '../composables/useTeamFollows';
import { useAuthStore } from '../stores/auth';
import { openNotificationSettings } from '../utils/notificationSettings';

const props = defineProps({
  tournamentId: { type: [Number, String], required: true },
  /** The team being shown ({ team_id, name }), or null. */
  team: { type: Object, default: null },
  ageGroupId: { type: [Number, String], default: null },
  ageName: { type: String, default: '' },
});

const authStore = useAuthStore();
const { follows, loaded, ensureLoaded } = useTeamFollows();

const storageKey = () => `mt.followPrompt.dismissed.${props.tournamentId}`;
const readDismissed = () => {
  try {
    return localStorage.getItem(storageKey()) === '1';
  } catch {
    return false;
  }
};
const dismissed = ref(readDismissed());
watch(
  () => props.tournamentId,
  () => {
    dismissed.value = readDismissed();
  }
);
const dismiss = () => {
  dismissed.value = true;
  try {
    localStorage.setItem(storageKey(), '1');
  } catch {
    // Private mode: hidden for this visit only.
  }
};

const teamLabel = computed(() =>
  [props.team?.name, props.ageName].filter(Boolean).join(' · ')
);

const mode = computed(() => {
  if (!authStore.isAuthenticated.value) return null;
  if (props.team?.team_id) return 'team';
  if (dismissed.value || !loaded.value) return null;
  return follows.value.length === 0 ? 'nudge' : null;
});

onMounted(() => {
  if (authStore.isAuthenticated.value && !loaded.value) ensureLoaded();
});
</script>
