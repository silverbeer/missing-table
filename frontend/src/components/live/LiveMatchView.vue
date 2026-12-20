<template>
  <!-- Dark in either theme: it is read at a pitch, often at night. -->
  <div class="dark flex min-h-screen flex-col bg-surface text-fg">
    <div
      class="sticky top-0 z-sticky flex items-center justify-between bg-card px-4 py-2"
    >
      <AppButton
        variant="quiet"
        class="min-w-[44px] text-2xl! no-underline!"
        aria-label="Back"
        data-testid="live-back"
        @click="$emit('back')"
        ><span aria-hidden="true">&larr;</span></AppButton
      >
      <span
        class="rounded bg-danger-solid px-3 py-1 text-sm font-bold text-white motion-safe:animate-pulse"
        >LIVE</span
      >
      <span class="flex w-11 justify-center">
        <span
          :class="[
            'h-2.5 w-2.5 rounded-full',
            isConnected ? 'bg-success' : 'bg-fg-muted',
          ]"
          role="img"
          :aria-label="isConnected ? 'Connected' : 'Not connected'"
        ></span>
      </span>
    </div>

    <EmptyState v-if="isLoading" class="m-4" role="status"
      >Loading match…</EmptyState
    >
    <EmptyState v-else-if="error" class="m-4" role="alert">
      {{ error }}
      <template #actions>
        <AppButton @click="fetchMatchState">Retry</AppButton>
      </template>
    </EmptyState>

    <!-- The space at the end is for the message box, which stays in view. -->
    <div
      v-else-if="matchState"
      class="mx-auto flex w-full flex-1 flex-col pb-24 sm:max-w-[640px] lg:max-w-[800px]"
    >
      <!-- Scoreboard -->
      <LiveScoreboard
        :match-state="matchState"
        :elapsed-time="clockDisplayFormatted"
        :match-period="matchPeriod"
        :is-in-stoppage="isInStoppage"
        :events="events"
      />

      <!-- Penalty shootout, kick by kick (SB-2127) -->
      <ShootoutTally
        v-if="matchState.shootout_start || kicks.length"
        :match-state="matchState"
        :kicks="kicks"
      />

      <!-- Live Instagram Stories switch (SB-2021): the owner only -->
      <InstagramStoriesSwitch
        v-if="canManage && instagramStories.available"
        :enabled="instagramStories.enabled"
        :set-enabled="setInstagramStories"
      />

      <!-- The final-score Instagram post, previewed first (SB-2038) -->
      <div
        v-if="canManage && showFinalButton"
        class="border-b border-line px-4 py-2.5"
        data-testid="ig-final-open"
      >
        <AppButton class="w-full" @click="finalSheetOpen = true"
          >Preview Instagram post</AppButton
        >
      </div>
      <InstagramFinalSheet
        v-if="canManage && instagramFinal.available"
        :open="finalSheetOpen"
        :match-id="matchId"
        @close="finalSheetOpen = false"
        @posted="instagramFinal = { ...instagramFinal, posted: true }"
      />

      <!-- Admin Controls -->
      <LiveAdminControls
        v-if="canManage"
        :match-state="matchState"
        :match-period="matchPeriod"
        :fetch-rosters="fetchTeamRosters"
        :fetch-lineups="fetchLineups"
        :save-lineup="saveLineup"
        :fetch-suspension-risk="fetchSuspensionRisk"
        :events="events"
        :pitch-events="pitchEvents"
        :post-substitution="postSubstitution"
        :post-position-change="postPositionChange"
        :shootout-kicks="kicks"
        :post-penalty-kick="postPenaltyKick"
        :undo-last-penalty-kick="undoLastPenaltyKick"
        :home-lineup="homeLineup"
        :away-lineup="awayLineup"
        :sport-type="sportType"
        @update-clock="handleUpdateClock"
        @post-goal="handlePostGoal"
        @post-card="handlePostCard"
        @reopen-match="handleReopenMatch"
        @open-stats="openStats"
      />

      <!-- Activity Stream -->
      <ActivityStream
        :events="shownEvents"
        :can-delete="canManage"
        :home-team-id="matchState.home_team_id"
        :current-user-id="currentUserId"
        @delete-event="handleDeleteEvent"
        @load-more="handleLoadMore"
        @report-event="openReport"
        @block-user="openBlock"
      />

      <!-- Message Input -->
      <MessageInput
        ref="messageInput"
        @send="handleSendMessage"
        :disabled="isSending"
        :error="sendError"
      />

      <ChatSafetyDialog
        :mode="dialogMode"
        :username="dialogEvent?.created_by_username || ''"
        :busy="dialogBusy"
        @close="closeDialog"
        @report="handleReport"
        @block="handleBlock"
        @agree="handleAgreeRules"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue';
import { useRouter } from 'vue-router';
import AppButton from '@/components/ui/AppButton.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import { ask, tell } from '@/composables/useMessages';
import { useLiveMatch } from '../../composables/useLiveMatch';
import LiveScoreboard from './LiveScoreboard.vue';
import LiveAdminControls from './LiveAdminControls.vue';
import ShootoutTally from './ShootoutTally.vue';
import InstagramStoriesSwitch from './InstagramStoriesSwitch.vue';
import InstagramFinalSheet from './InstagramFinalSheet.vue';
import ActivityStream from './ActivityStream.vue';
import MessageInput from './MessageInput.vue';
import ChatSafetyDialog from './ChatSafetyDialog.vue';
import { useAuthStore } from '../../stores/auth';
import { useBlockedUsers } from '../../composables/useBlockedUsers';
import {
  chatPostErrorMessage,
  chatRulesKey,
  visibleEvents,
} from '../../utils/chatSafety';

const props = defineProps({
  matchId: {
    type: Number,
    required: true,
  },
});

defineEmits(['back']);

const {
  matchState,
  events,
  pitchEvents,
  shootoutKicks,
  isLoading,
  error,
  isConnected,
  clockDisplayFormatted,
  isInStoppage,
  matchPeriod,
  canManage,
  instagramStories,
  instagramFinal,
  setInstagramStories,
  updateClock,
  reopenMatch,
  postGoal,
  postCard,
  postSubstitution,
  postPositionChange,
  postPenaltyKick,
  undoLastPenaltyKick,
  postMessage,
  deleteEvent,
  loadMoreEvents,
  fetchMatchState,
  fetchTeamRosters,
  // Lineup
  homeLineup,
  awayLineup,
  fetchLineups,
  saveLineup,
  fetchSuspensionRisk,
} = useLiveMatch(props.matchId);

// Every shootout kick (SB-2127); [] when there has been no shootout.
const kicks = computed(() => shootoutKicks?.value || []);

const sportType = computed(() => matchState.value?.sport_type || 'soccer');

const isSending = ref(false);

// ── Chat safety (SB-1324) ──
const authStore = useAuthStore();
const blockedUsers = useBlockedUsers();

const currentUserId = computed(() =>
  authStore.state.user?.id ? String(authStore.state.user.id) : null
);

// Reads already leave blocked authors' chat out; this hides what arrives
// over realtime and what was on screen when someone was blocked. Chat only:
// goals and cards a blocked user recorded stay.
const shownEvents = computed(() =>
  visibleEvents(events.value, blockedUsers.blockedIds.value)
);

const messageInput = ref(null);
const sendError = ref('');
const dialogMode = ref(null);
const dialogEvent = ref(null);
const dialogBusy = ref(false);
// A message held back while the chat rules prompt is open.
let pendingMessage = null;

function closeDialog() {
  dialogMode.value = null;
  dialogEvent.value = null;
  pendingMessage = null;
}

function openReport(event) {
  sendError.value = '';
  dialogEvent.value = event;
  dialogMode.value = 'report';
}

function openBlock(event) {
  sendError.value = '';
  dialogEvent.value = event;
  dialogMode.value = 'block';
}

async function handleReport(reason) {
  const event = dialogEvent.value;
  if (!event) return;
  dialogBusy.value = true;
  try {
    // The server blocks the author too; report() hides their chat at once.
    await blockedUsers.report(props.matchId, event.id, reason);
    dialogEvent.value = null;
    dialogMode.value = 'reported';
  } catch (err) {
    closeDialog();
    sendError.value = err.message || 'Failed to report message';
  } finally {
    dialogBusy.value = false;
  }
}

async function handleBlock() {
  const authorId = dialogEvent.value?.created_by;
  if (!authorId) return;
  dialogBusy.value = true;
  try {
    await blockedUsers.block(authorId);
    closeDialog();
  } catch (err) {
    closeDialog();
    sendError.value = err.message || 'Failed to block user';
  } finally {
    dialogBusy.value = false;
  }
}

function rulesAccepted() {
  if (!currentUserId.value) return true;
  try {
    return localStorage.getItem(chatRulesKey(currentUserId.value)) === '1';
  } catch {
    return false;
  }
}

function handleAgreeRules() {
  try {
    localStorage.setItem(chatRulesKey(currentUserId.value), '1');
  } catch {
    // Storage unavailable: they will be asked again next time.
  }
  const message = pendingMessage;
  closeDialog();
  if (message) handleSendMessage(message);
}

// SB-2038: nothing posts to Instagram on its own. Ending the match opens the
// final-score post's preview; closing it leaves the button to come back to.
const finalSheetOpen = ref(false);
const showFinalButton = computed(
  () =>
    instagramFinal.value.available &&
    !instagramFinal.value.posted &&
    (!!matchState.value?.match_end_time ||
      ['completed', 'forfeit'].includes(matchState.value?.match_status))
);

async function handleUpdateClock(action) {
  const result = await updateClock(action);
  if (!result.success) {
    tell(result.error || 'Failed to update clock', 'danger');
    return;
  }
  const name = typeof action === 'object' ? action?.action : action;
  if (
    name === 'end_match' &&
    instagramFinal.value.available &&
    !instagramFinal.value.posted
  ) {
    finalSheetOpen.value = true;
  }
}

// The stats editor is on the match page (SB-2204).
const router = useRouter();
function openStats() {
  router.push({
    name: 'match',
    params: { id: props.matchId },
    hash: '#match-stats',
  });
}

async function handleReopenMatch() {
  const result = await reopenMatch();
  if (!result.success) {
    tell(result.error || 'Failed to reopen match', 'danger');
  }
}

async function handlePostGoal({
  teamId,
  playerName,
  message,
  playerId,
  assistPlayerId,
}) {
  const result = await postGoal(
    teamId,
    playerName,
    message,
    playerId,
    assistPlayerId
  );
  if (!result.success) {
    tell(result.error || 'Failed to post goal', 'danger');
  }
}

async function handlePostCard({
  teamId,
  playerId,
  playerName,
  cardType,
  message,
}) {
  const result = await postCard(
    teamId,
    playerId,
    cardType,
    message,
    playerName
  );
  if (!result.success) {
    tell(result.error || 'Failed to record card', 'danger');
  }
}

async function handleSendMessage(message) {
  if (!message.trim()) return;

  if (!rulesAccepted()) {
    pendingMessage = message;
    dialogMode.value = 'rules';
    return;
  }

  isSending.value = true;
  sendError.value = '';
  try {
    const result = await postMessage(message);
    if (result.success) {
      messageInput.value?.clear();
    } else {
      sendError.value = chatPostErrorMessage(result.status, result.error);
    }
  } finally {
    isSending.value = false;
  }
}

async function handleDeleteEvent(eventId) {
  const sure = await ask({
    title: 'Delete this event?',
    message: 'If this is a goal, the score will be updated.',
    confirmText: 'Delete',
    danger: true,
  });
  if (!sure) return;

  const result = await deleteEvent(eventId);
  if (!result.success) {
    tell(result.error || 'Failed to delete event', 'danger');
  }
}

async function handleLoadMore() {
  if (events.value.length === 0) return;
  const lastEvent = events.value[events.value.length - 1];
  await loadMoreEvents(lastEvent.id);
}
</script>
