<template>
  <div v-if="visible" class="inline-flex flex-col items-start gap-1.5">
    <button
      type="button"
      :class="[
        'inline-flex min-h-[44px] items-center gap-1.5 whitespace-nowrap rounded-full border px-3.5 text-[13px] font-bold transition-colors disabled:cursor-progress disabled:opacity-70',
        'focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2',
        following
          ? 'border-transparent bg-pitch text-white'
          : 'border-line bg-card text-fg hover:border-fg-muted',
        onClub
          ? 'border-white/60 focus-visible:outline-white'
          : 'focus-visible:outline-brand-400',
      ]"
      :disabled="busy"
      :aria-pressed="following"
      :aria-label="
        following
          ? `Unfollow ${teamName || 'team'}`
          : `Follow ${teamName || 'team'}`
      "
      data-testid="follow-button"
      @click="onClick"
    >
      <svg
        class="h-4 w-4 shrink-0"
        viewBox="0 0 20 20"
        fill="currentColor"
        aria-hidden="true"
      >
        <path fill-rule="evenodd" :d="following ? TICK : PLUS" />
      </svg>
      {{ label }}
    </button>

    <!-- A follow that failed says so (SB-1921); before, the button just
         stayed on Follow and looked broken. -->
    <p
      v-if="failed"
      :class="['text-xs font-bold', onClub ? CLUB_PILL : 'text-danger']"
      role="alert"
      data-testid="follow-error"
    >
      {{ failed }}
    </p>

    <!-- Following a team only saves it to a list — it does NOT turn on push.
         Before SB-810 nothing said so, so users tapped Follow, saw green, and
         waited for alerts that were never coming. -->
    <button
      v-if="following && !alertsLive"
      type="button"
      :class="[
        'inline-flex min-h-[32px] items-center gap-1.5 whitespace-nowrap text-xs font-bold hover:underline',
        'focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2',
        onClub
          ? `${CLUB_PILL} focus-visible:outline-white`
          : 'rounded-full bg-warning/10 px-3 text-warning focus-visible:outline-brand-400',
      ]"
      data-testid="follow-alerts-hint"
      @click="openGuide"
    >
      <span
        class="h-1.5 w-1.5 shrink-0 rounded-full bg-accent-400"
        aria-hidden="true"
      ></span>
      Alerts aren’t on yet — set up
    </button>
  </div>
</template>

<script setup>
import { computed, ref, onMounted } from 'vue';
import { useAuthStore } from '../../stores/auth';
import { useTeamFollows } from '../../composables/useTeamFollows';
import {
  useNotificationSetup,
  openSetupGuide,
} from '../../composables/useNotificationSetup';

const props = defineProps({
  teamId: { type: [Number, String], required: true },
  teamName: { type: String, default: '' },
  // The squad being viewed (SB-1618). Null follows every age group.
  ageGroupId: { type: [Number, String], default: null },
  // On a header in the club's colours: whatever sits there needs its own
  // background, or it can vanish into the kit (SB-2222).
  onClub: { type: Boolean, default: false },
});

const PLUS =
  'M10 3a1 1 0 011 1v5h5a1 1 0 110 2h-5v5a1 1 0 11-2 0v-5H4a1 1 0 110-2h5V4a1 1 0 011-1z';
const TICK =
  'M16.704 5.293a1 1 0 010 1.414l-7.5 7.5a1 1 0 01-1.414 0l-3.5-3.5a1 1 0 011.414-1.414L8.5 12.086l6.79-6.793a1 1 0 011.414 0z';
const CLUB_PILL = 'rounded-full bg-card px-3 text-fg';

const authStore = useAuthStore();
const { isFollowing, toggle, ensureLoaded, loaded, follows } = useTeamFollows();
const { isComplete, shouldPromptUnprompted } = useNotificationSetup();

// "Live" means a push would actually arrive: installed where required,
// permission granted, and a subscription registered on the backend.
const alertsLive = computed(() => isComplete.value);

const busy = ref(false);
const failed = ref(null);

// Hide entirely when unauthenticated (v1 decision — no login funnel).
const visible = computed(() => authStore.isAuthenticated.value);

const following = computed(() => isFollowing(props.teamId, props.ageGroupId));

const label = computed(() => {
  if (busy.value) return 'Following…';
  return following.value ? 'Following' : 'Follow';
});

function openGuide() {
  openSetupGuide('follow');
}

async function onClick() {
  if (busy.value) return;
  const wasFollowing = following.value;
  // Their very first follow is the one moment where the gap between "saved to
  // a list" and "a push will reach me" is both invisible and freshly relevant.
  // Later follows get the persistent hint chip instead — opening a modal on
  // every follow would be nagging, not teaching.
  const isFirstEverFollow = !wasFollowing && follows.value.length === 0;
  busy.value = true;
  try {
    failed.value = null;
    const result = await toggle(props.teamId, props.ageGroupId);
    if (result?.success === false) {
      failed.value = wasFollowing
        ? "Couldn't unfollow. Try again."
        : "Couldn't follow this team. Try again.";
    }
    if (
      isFirstEverFollow &&
      result?.success !== false &&
      shouldPromptUnprompted.value
    ) {
      openSetupGuide('follow');
    }
  } finally {
    busy.value = false;
  }
}

onMounted(() => {
  if (visible.value && !loaded.value) ensureLoaded();
});
</script>
