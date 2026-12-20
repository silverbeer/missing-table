<template>
  <AppCard data-testid="invite-success-message">
    <AppNotice tone="success">Invite Created Successfully!</AppNotice>

    <dl class="my-4 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
      <template v-for="[label, value] in details" :key="label">
        <dt class="font-medium">{{ label }}:</dt>
        <dd class="min-w-0 wrap-break-word">{{ value }}</dd>
      </template>
    </dl>

    <p class="mb-2 text-sm font-medium">Invite Message (copy and send):</p>
    <pre
      class="mb-3 whitespace-pre-wrap wrap-break-word rounded-lg border border-line bg-surface-alt p-3 font-sans text-sm"
      >{{ message }}</pre>
    <div class="flex flex-wrap gap-2">
      <AppButton
        variant="primary"
        data-testid="copy-invite-message-button"
        @click="copy(message, 'Message copied to clipboard!')"
      >
        Copy Message
      </AppButton>
      <AppButton
        data-testid="copy-invite-link-button"
        @click="
          copy(
            registrationLink(invite.invite_code, origin),
            'Registration link copied to clipboard!'
          )
        "
      >
        Copy Link Only
      </AppButton>
    </div>
  </AppCard>
</template>

<script setup>
import { computed } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCard from '@/components/ui/AppCard.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import { tell } from '@/composables/useMessages';
import { dateTime } from '@/utils/dates';
import {
  inviteMessage,
  inviteTypeLabel,
  registrationLink,
} from '@/utils/invites';

/** An invitation just made: what it is, and the message to send with it. */
const props = defineProps({
  invite: { type: Object, required: true },
  teams: { type: Array, default: () => [] },
  clubs: { type: Array, default: () => [] },
  ageGroups: { type: Array, default: () => [] },
});

const origin = window.location.origin;
const nameIn = (list, id) =>
  id ? list.find(item => item.id === id)?.name || 'Unknown' : null;

const club = computed(() => nameIn(props.clubs, props.invite.club_id));
const team = computed(() => nameIn(props.teams, props.invite.team_id));
const ageGroup = computed(() =>
  nameIn(props.ageGroups, props.invite.age_group_id)
);

const details = computed(() =>
  [
    ['Type', inviteTypeLabel(props.invite.invite_type)],
    ['Club', club.value],
    ['Team', team.value],
    ['Age Group', ageGroup.value],
    [
      'Shirt Number',
      props.invite.jersey_number && `#${props.invite.jersey_number}`,
    ],
    ['Note', props.invite.note],
    ['Expires', dateTime(props.invite.expires_at)],
  ].filter(([, value]) => value)
);

const message = computed(() =>
  inviteMessage(props.invite, {
    origin,
    orgName:
      club.value ||
      (team.value && ageGroup.value
        ? `${team.value} (${ageGroup.value})`
        : team.value) ||
      '',
  })
);

const copy = async (text, done) => {
  try {
    await navigator.clipboard.writeText(text);
    tell(done);
  } catch (err) {
    console.error('Failed to copy:', err);
    tell('Failed to copy. Please select and copy manually.', 'danger');
  }
};
</script>
