<template>
  <!-- Cards on a phone, where nine columns do not fit. -->
  <ul class="space-y-3 sm:hidden">
    <li
      v-for="invite in invites"
      :key="invite.id"
      class="space-y-1 rounded-xl border border-line bg-card p-3 text-sm text-fg"
    >
      <div class="mb-2 flex flex-wrap items-start justify-between gap-2">
        <span class="font-mono font-medium">{{ invite.invite_code }}</span>
        <InviteStatus :invite="invite" />
      </div>
      <p>{{ inviteTypeLabel(invite.invite_type) }} · {{ invitedTo(invite) }}</p>
      <p v-if="invite.email" class="wrap-break-word text-fg-muted">
        {{ invite.email }}
      </p>
      <p
        v-if="inviteDeliveryHint(invite)"
        class="text-xs text-danger"
        data-testid="invite-delivery-hint"
      >
        {{ inviteDeliveryHint(invite) }}
      </p>
      <p v-if="redeemedBy(invite)">
        <span class="text-fg-muted">Used by:</span> {{ redeemedBy(invite) }}
      </p>
      <InviteTestflight
        :invite="invite"
        :is-admin="isAdmin"
        :busy="busyId === invite.id"
        @retry="$emit('retry-testflight', invite)"
      />
      <p v-if="invite.note" class="text-xs italic">{{ invite.note }}</p>
      <p class="text-xs text-fg-muted">{{ dateTime(invite.created_at) }}</p>
      <InviteActions
        class="border-t border-line pt-1"
        :invite="invite"
        :is-admin="isAdmin"
        :busy="busyId === invite.id"
        @view="$emit('view', invite)"
        @resend="$emit('resend', invite)"
        @cancel="$emit('cancel', invite)"
      />
    </li>
  </ul>

  <AdminTable
    class="hidden sm:block"
    data-testid="invites-table"
    :columns="[
      'Code',
      'Type',
      'Club/Team',
      'Email Sent To',
      'Status',
      'Used By',
      'Note',
      'Created',
      'Actions',
    ]"
  >
    <tr
      v-for="invite in invites"
      :key="invite.id"
      :data-testid="`invite-row-${invite.id}`"
      data-invite-row
    >
      <td class="whitespace-nowrap font-mono" data-testid="invite-code">
        {{ invite.invite_code }}
      </td>
      <td class="whitespace-nowrap">
        {{ inviteTypeLabel(invite.invite_type) }}
      </td>
      <td class="min-w-40">{{ invitedTo(invite) }}</td>
      <td data-testid="invite-email-cell">
        <p v-if="invite.email" class="whitespace-nowrap">{{ invite.email }}</p>
        <span v-else class="text-fg-muted">—</span>
        <p
          v-if="inviteDeliveryHint(invite)"
          class="mt-1 text-xs text-danger"
          data-testid="invite-delivery-hint"
        >
          {{ inviteDeliveryHint(invite) }}
        </p>
        <InviteTestflight
          class="mt-1"
          :invite="invite"
          :is-admin="isAdmin"
          :busy="busyId === invite.id"
          @retry="$emit('retry-testflight', invite)"
        />
      </td>
      <td><InviteStatus :invite="invite" /></td>
      <td class="whitespace-nowrap">{{ redeemedBy(invite) || '—' }}</td>
      <td class="max-w-xs text-fg-muted">
        <span class="block truncate" :title="invite.note || undefined">{{
          invite.note || '—'
        }}</span>
      </td>
      <td class="whitespace-nowrap text-fg-muted">
        {{ dateTime(invite.created_at) }}
      </td>
      <td>
        <InviteActions
          class="-my-3"
          :invite="invite"
          :is-admin="isAdmin"
          :busy="busyId === invite.id"
          @view="$emit('view', invite)"
          @resend="$emit('resend', invite)"
          @cancel="$emit('cancel', invite)"
        />
      </td>
    </tr>
  </AdminTable>
</template>

<script setup>
import { dateTime } from '@/utils/dates';
import { inviteDeliveryHint } from '@/utils/emailDelivery';
import { invitedTo, inviteTypeLabel, redeemedBy } from '@/utils/invites';
import AdminTable from '../AdminTable.vue';
import InviteActions from './InviteActions.vue';
import InviteStatus from './InviteStatus.vue';
import InviteTestflight from './InviteTestflight.vue';

/** The invitations this person has sent. */
defineProps({
  invites: { type: Array, required: true },
  busyId: { type: String, default: null },
  isAdmin: { type: Boolean, default: false },
});
defineEmits(['view', 'resend', 'cancel', 'retry-testflight']);
</script>
