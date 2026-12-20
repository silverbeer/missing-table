<template>
  <AppCard class="mt-3 sm:mt-6" data-testid="notifications-card">
    <h3 class="text-lg font-bold">Notifications</h3>
    <p class="mb-4 mt-1 text-sm text-fg-muted">
      Get a push when a team you follow scores, kicks off, hits halftime, or
      finishes.
    </p>

    <!-- iOS-not-standalone gate. This used to be the end of the road: it told
         users to install but pointed at nothing, and the install banner it
         referred to wasn't clickable either (SB-810). Now it opens the guide. -->
    <AppNotice v-if="isIosBlocked" tone="warning">
      <strong class="block">
        Add Missing Table to your home screen first.
      </strong>
      iPhones only allow notifications from apps on the home screen — a browser
      tab can't receive them. It's a one-time setup and takes about 15 seconds.
      <AppButton
        variant="primary"
        class="my-2 w-full"
        data-testid="notifications-ios-guide"
        @click="openGuide"
      >
        Show me how
      </AppButton>
    </AppNotice>

    <AppNotice v-else-if="isBlocked">
      <strong class="block">Notifications blocked.</strong>
      Open your browser's site settings for missingtable.com and allow
      notifications, then refresh.
    </AppNotice>

    <AppNotice v-else-if="!isSupported" tone="info">
      <strong class="block">Not supported on this browser.</strong>
      Try Chrome, Edge, Firefox, or Safari 16.4+.
    </AppNotice>

    <div v-else class="flex flex-col items-start gap-2.5">
      <AppButton
        v-if="!isEnabled"
        variant="primary"
        class="w-full"
        :disabled="loading"
        @click="onEnable"
      >
        {{ loading ? 'Enabling…' : 'Enable push notifications on this device' }}
      </AppButton>
      <template v-else>
        <p
          class="inline-flex items-center gap-2 rounded-full bg-success/15 px-3 py-1.5 text-[13px] font-semibold text-success"
        >
          <span
            class="h-2 w-2 rounded-full bg-success"
            aria-hidden="true"
          ></span>
          Notifications enabled on this device
        </p>
        <AppButton :disabled="loading" @click="onTest">
          {{ loading ? 'Sending…' : 'Send test notification' }}
        </AppButton>
      </template>

      <AppNotice v-if="lastError" class="w-full">{{ lastError }}</AppNotice>
      <AppNotice v-if="lastMessage" tone="success" class="w-full">
        {{ lastMessage }}
      </AppNotice>
    </div>

    <template v-if="isSupported">
      <div v-if="subscriptions.length" :class="SECTION">
        <h4 :class="HEADING">Devices receiving notifications</h4>
        <ul class="space-y-2">
          <ListRow
            v-for="sub in subscriptions"
            :key="sub.id"
            :title="sub.device_label || 'Unknown device'"
            :note="`Last seen ${formatDate(sub.last_seen_at)}`"
          >
            <AppButton :disabled="loading" @click="onRevoke(sub.id)">
              Revoke
            </AppButton>
          </ListRow>
        </ul>
      </div>

      <!-- Notification preferences (SB-57) -->
      <div :class="SECTION">
        <h4 :class="HEADING">What to notify me about</h4>
        <ul>
          <li v-for="pref in PREFERENCES" :key="pref.id">
            <AppCheck
              class="w-full rounded-lg px-3 font-medium hover:bg-surface-alt"
              :model-value="
                pref.id === 'cards' ? cardsEnabled : preferences[pref.id]
              "
              :disabled="!preferencesLoaded"
              :data-testid="`pref-toggle-${pref.id}`"
              @update:model-value="onTogglePref(pref.id, $event)"
            >
              {{ pref.label }}
            </AppCheck>
          </li>
        </ul>
        <AppNotice v-if="preferencesError">
          Couldn't save preference: {{ preferencesError }}
        </AppNotice>
      </div>

      <!-- Match alerts (read-only summary; same follows as the profile card).
           Hidden on the fan profile, whose Match alerts card sits just above. -->
      <div v-if="showFollows" :class="SECTION" data-testid="your-match-alerts">
        <h4 :class="HEADING">Your match alerts</h4>
        <p v-if="!follows.length" class="text-sm text-fg-muted">
          No match alerts yet. Tap "Follow" on a match, on a team in a
          tournament, or on a team's page in the Fixtures tab, or choose squads
          on your profile.
        </p>
        <ul v-else class="space-y-2">
          <ListRow
            v-for="f in follows"
            :key="`${f.team_id}:${f.age_group_id ?? 'all'}`"
            :title="followPrimaryLabel(f)"
            :note="
              f.age_group?.name
                ? `${f.age_group.name} only`
                : 'Showing all age groups'
            "
            :data-testid="
              f.age_group_id
                ? `follow-item-${f.team_id}-${f.age_group_id}`
                : `follow-item-${f.team_id}`
            "
          >
            <template
              v-if="
                f.team?.club?.name && f.team.club.name !== (f.team?.name || '')
              "
              #default
            >
              <span class="text-xs text-fg-muted" data-testid="follow-club">
                {{ f.team.club.name }}
              </span>
            </template>
          </ListRow>
        </ul>
      </div>

      <!-- Followed brackets (tournament + group + age group) -->
      <div :class="SECTION">
        <h4 :class="HEADING">Brackets you follow</h4>
        <p v-if="!bracketFollows.length" class="text-sm text-fg-muted">
          You aren't following any tournament brackets yet. Open a tournament's
          Bracket or Standings view and tap "Follow this bracket" to get a push
          at full time for every match in it.
        </p>
        <ul v-else class="space-y-2">
          <ListRow
            v-for="b in bracketFollows"
            :key="`${b.tournament_id}:${b.tournament_group}:${b.age_group_id}`"
            :title="bracketPrimaryLabel(b)"
            note="Full-time scores only"
            :data-testid="`bracket-follow-item-${b.tournament_id}-${b.age_group_id}`"
          >
            <AppButton
              :disabled="bracketLoading"
              data-testid="unfollow-bracket"
              @click="onUnfollowBracket(b)"
            >
              Unfollow
            </AppButton>
          </ListRow>
        </ul>
      </div>
    </template>
  </AppCard>
</template>

<script setup>
import { ref, onMounted } from 'vue';
import AppButton from '../ui/AppButton.vue';
import AppCard from '../ui/AppCard.vue';
import AppCheck from '../ui/AppCheck.vue';
import AppNotice from '../ui/AppNotice.vue';
import ListRow from './ListRow.vue';
import { usePushNotifications } from '../../composables/usePushNotifications';
import { useTeamFollows } from '../../composables/useTeamFollows';
import { useBracketFollows } from '../../composables/useBracketFollows';
import { useNotificationPreferences } from '../../composables/useNotificationPreferences';
import { openSetupGuide } from '../../composables/useNotificationSetup';

const SECTION = 'mt-5 border-t border-line pt-4';
const HEADING = 'mb-2.5 text-sm font-semibold text-fg-muted';
const PREFERENCES = [
  { id: 'kickoff', label: 'Kick-off' },
  { id: 'goal', label: 'Goals' },
  { id: 'halftime', label: 'Half-time' },
  { id: 'fulltime', label: 'Full-time' },
  { id: 'cards', label: 'Cards (yellow + red)' },
];

defineProps({
  // SB-1678: false where a Match alerts card already lists the follows.
  showFollows: { type: Boolean, default: true },
});

const {
  isSupported,
  isEnabled,
  isBlocked,
  isIosBlocked,
  loading,
  lastError,
  enable,
  disable,
  listSubscriptions,
  sendTest,
} = usePushNotifications();

// Shared singleton (SB-55): same `follows` reactive list every FollowButton mutates.
const { follows, refresh: refreshFollows } = useTeamFollows();

// Bracket follows (tournament + group + age group). Same singleton the
// tournament-page toggle mutates, so unfollowing here updates that toggle too.
const {
  follows: bracketFollows,
  loading: bracketLoading,
  ensureLoaded: ensureBracketFollowsLoaded,
  unfollow: unfollowBracket,
} = useBracketFollows();

// Per-event preferences (SB-57).
const {
  preferences,
  cardsEnabled,
  loaded: preferencesLoaded,
  error: preferencesError,
  ensureLoaded: ensurePreferencesLoaded,
  setPreference,
  setCards,
} = useNotificationPreferences();

function openGuide() {
  openSetupGuide('install');
}

const subscriptions = ref([]);
const lastMessage = ref('');

async function refresh() {
  if (!isSupported.value) return;
  const [subs] = await Promise.all([
    listSubscriptions(),
    refreshFollows(),
    ensureBracketFollowsLoaded(),
    ensurePreferencesLoaded(),
  ]);
  subscriptions.value = subs;
}

// "2026 National Academy Championships · Bracket A · U14"
function bracketPrimaryLabel(b) {
  const tourney = b.tournament?.name || `Tournament #${b.tournament_id}`;
  const age = b.age_group?.name;
  const parts = [tourney, b.tournament_group];
  if (age) parts.push(age);
  return parts.join(' · ');
}

async function onUnfollowBracket(b) {
  await unfollowBracket(b.tournament_id, b.tournament_group, b.age_group_id);
}

// Cards is one box for two events.
async function onTogglePref(id, enabled) {
  if (id === 'cards') await setCards(enabled);
  else await setPreference(id, enabled);
}

// SB-65: disambiguate follow rows. For MLS Next teams the team name often
// equals the club name (e.g. "IFA / IFA"), making the list look like it's
// about clubs. Append the league + division when we have them.
function followPrimaryLabel(f) {
  const name = f.team?.name || `Team #${f.team_id}`;
  const league = f.team?.division?.leagues?.name;
  const division = f.team?.division?.name;
  const parts = [name];
  if (league) parts.push(league);
  if (division) parts.push(division);
  return parts.join(' · ');
}

async function onEnable() {
  lastMessage.value = '';
  const result = await enable();
  if (result.success) {
    lastMessage.value = 'Notifications are now enabled on this device.';
    await refresh();
  }
}

async function onTest() {
  lastMessage.value = '';
  const result = await sendTest();
  if (result.success) {
    const sent = result.data?.sent ?? 0;
    const failed = result.data?.failed ?? 0;
    lastMessage.value =
      sent > 0
        ? `Test sent to ${sent} device${sent === 1 ? '' : 's'}.`
        : failed > 0
          ? `Test failed on all ${failed} device${failed === 1 ? '' : 's'} — check the device-list status above.`
          : 'No devices registered yet.';
  }
}

async function onRevoke(subscriptionId) {
  lastMessage.value = '';
  const result = await disable(subscriptionId);
  if (result.success) {
    lastMessage.value = 'Device removed.';
    await refresh();
  }
}

function formatDate(iso) {
  if (!iso) return 'unknown';
  try {
    const d = new Date(iso);
    return d.toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

onMounted(refresh);
</script>
