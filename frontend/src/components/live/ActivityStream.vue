<template>
  <div class="flex-1 p-4">
    <EmptyState v-if="!events.length">No activity yet</EmptyState>

    <ul v-else class="space-y-3">
      <li
        v-for="event in events"
        :key="event.id"
        :class="[
          'flex items-start gap-3 rounded-lg border-l-4 bg-card p-3',
          kindOf(event).edge,
        ]"
        :data-kind="event.event_type"
        data-testid="activity-row"
      >
        <span
          class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-surface-alt text-lg"
          data-testid="activity-icon"
        >
          <CardIcon v-if="kindOf(event).card" :kind="kindOf(event).card" />
          <span v-else aria-hidden="true">{{ kindOf(event).icon }}</span>
        </span>

        <div class="min-w-0 flex-1 break-words">
          <div class="mb-1 flex flex-wrap items-center gap-2 text-sm">
            <span
              v-if="event.event_type === 'message'"
              class="font-semibold text-fg-muted"
              data-testid="activity-author"
              >{{ event.created_by_username || 'Anonymous' }}</span
            >
            <span
              v-else-if="event.match_minute"
              class="font-bold"
              data-testid="activity-minute"
              >{{ minuteOf(event) }}</span
            >
            <span class="text-xs text-fg-muted">{{
              clock(event.created_at)
            }}</span>
            <StatusBadge
              v-if="kindOf(event).side && event.team_id"
              :tone="event.team_id === homeTeamId ? 'info' : 'neutral'"
              data-testid="activity-side"
              >{{ event.team_id === homeTeamId ? 'HOME' : 'AWAY' }}</StatusBadge
            >
          </div>
          <p v-if="kindOf(event).named" class="font-bold">
            {{ event.player_name }}
          </p>
          <p
            v-if="event.message"
            :class="['text-sm', kindOf(event).text]"
            data-testid="activity-text"
          >
            {{ event.message }}
          </p>
          <!-- Report and Block on other people's chat; Delete on your own
               (managers can still delete anyone's): SB-1324. -->
          <div
            v-if="event.event_type === 'message' && isOthers(event)"
            class="-ml-2 flex gap-2"
            data-testid="chat-actions"
          >
            <AppButton
              variant="quiet"
              class="text-xs! text-fg-muted!"
              data-testid="report-message"
              @click="$emit('report-event', event)"
              >Report</AppButton
            >
            <AppButton
              v-if="event.created_by"
              variant="quiet"
              class="text-xs! text-fg-muted!"
              data-testid="block-user"
              @click="$emit('block-user', event)"
              >Block</AppButton
            >
          </div>
        </div>

        <AppButton
          v-if="mayDelete(event)"
          variant="quiet"
          class="-mr-2 -mt-2 min-w-[44px] text-fg-muted! no-underline! hover:text-danger!"
          :title="`Delete ${kindOf(event).noun}`"
          :aria-label="`Delete ${kindOf(event).noun}`"
          :data-testid="
            event.event_type === 'message' ? 'delete-message' : 'delete-event'
          "
          @click="$emit('delete-event', event.id)"
          >&#10005;</AppButton
        >
      </li>
    </ul>

    <AppButton
      v-if="events.length >= 20"
      class="mt-3 w-full"
      data-testid="load-more"
      @click="$emit('load-more')"
      >Load more...</AppButton
    >
  </div>
</template>

<script setup>
import CardIcon from '@/components/match/CardIcon.vue';
import AppButton from '@/components/ui/AppButton.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { clock } from '@/utils/dates';

/**
 * What has happened in the match, newest first, with the chat among it. Only a
 * 'message' is chat: it alone has Report and Block (SB-1354).
 */
const props = defineProps({
  events: { type: Array, default: () => [] },
  canDelete: { type: Boolean, default: false },
  homeTeamId: { type: Number, required: true },
  // The signed-in user's id; null when signed out (no chat actions then).
  currentUserId: { type: String, default: null },
});
defineEmits(['delete-event', 'load-more', 'report-event', 'block-user']);

// `named`: the player is the news. `side`: say whose it was.
const KINDS = {
  goal: {
    icon: '⚽',
    edge: 'border-success',
    named: true,
    side: true,
    noun: 'goal',
  },
  yellow_card: {
    card: 'yellow',
    edge: 'border-warning',
    named: true,
    side: true,
    noun: 'card',
  },
  red_card: {
    card: 'red',
    edge: 'border-danger',
    named: true,
    side: true,
    noun: 'card',
  },
  substitution: {
    icon: '⇄',
    edge: 'border-brand-400',
    side: true,
    text: 'font-semibold',
    noun: 'substitution',
  },
  position_change: {
    icon: '↔',
    edge: 'border-brand-400',
    side: true,
    text: 'font-semibold',
    noun: 'position change',
  },
  status_change: {
    icon: '🕑',
    edge: 'border-fg-muted',
    text: 'font-semibold',
    fixed: true,
  },
  message: { icon: '💬', edge: 'border-transparent', noun: 'message' },
};
const OTHER_KIND = {
  icon: '•',
  edge: 'border-transparent',
  text: 'text-fg-muted',
  noun: 'event',
};
const kindOf = event => KINDS[event.event_type] || OTHER_KIND;

const isMine = event =>
  !!props.currentUserId &&
  !!event.created_by &&
  String(event.created_by) === props.currentUserId;
const isOthers = event => !!props.currentUserId && !isMine(event);
const mayDelete = event =>
  !kindOf(event).fixed &&
  (props.canDelete || (event.event_type === 'message' && isMine(event)));

// "45+2'" in stoppage time.
const minuteOf = event =>
  `${event.match_minute}${event.extra_time ? `+${event.extra_time}` : ''}'`;
</script>
