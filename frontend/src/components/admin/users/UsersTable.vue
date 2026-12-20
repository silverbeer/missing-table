<template>
  <AdminTable
    :columns="[
      'Username',
      'Display Name',
      'Email',
      'Role',
      'Team',
      'Club',
      'Last Login',
      'Joined',
      { label: 'Edit', hidden: true },
    ]"
  >
    <tr v-for="user in users" :key="user.id">
      <td class="font-mono">{{ user.username }}</td>
      <td class="text-fg-muted">{{ user.display_name || '—' }}</td>
      <!-- A blank cell reads as "nothing to see"; it means a password reset
           cannot reach this person. Not in the warning colour: here that
           means a missing team or club. -->
      <td class="text-fg-muted">
        <span v-if="contactEmail(user)" data-testid="user-email">{{
          contactEmail(user)
        }}</span>
        <span
          v-else
          class="text-xs italic"
          title="No address on file — a password reset or invite has nowhere to go."
          data-testid="user-email-missing"
          >No email</span
        >
      </td>
      <td class="whitespace-nowrap">
        <RoleBadge :role="user.role" :label="user.role ? null : 'user'" />
        <span
          v-if="user.android_user"
          class="ml-1"
          title="Android user: sees the Android app download link"
          data-testid="android-user-badge"
          >📱</span
        >
      </td>
      <td
        v-for="kind in ['team', 'club']"
        :key="kind"
        :class="
          lacksAffiliation(user, kind)
            ? 'font-semibold text-warning'
            : 'text-fg-muted'
        "
        :title="lacksAffiliation(user, kind) ? `No ${kind} set` : undefined"
        :data-testid="
          lacksAffiliation(user, kind) ? `missing-${kind}` : undefined
        "
      >
        {{
          user[`${kind}_name`] ||
          (user[`${kind}_id`] ? `#${user[`${kind}_id`]}` : '—')
        }}
      </td>
      <td class="text-fg-muted">
        <template v-if="user.last_login_at">
          <span
            :class="user.last_login_success ? 'text-success' : 'text-danger'"
            :title="user.last_login_success ? 'Success' : 'Failed'"
            >{{ user.last_login_success ? '✓' : '✗' }}</span
          >
          {{ dateTime(user.last_login_at) }}
        </template>
        <span v-else class="italic">Never</span>
      </td>
      <td class="text-fg-muted">{{ dayMonthYear(user.created_at) }}</td>
      <td>
        <AppButton
          class="-my-2"
          :data-testid="`edit-user-${user.username}`"
          @click="$emit('edit', user)"
        >
          Edit
        </AppButton>
      </td>
    </tr>
  </AdminTable>
</template>

<script setup>
import RoleBadge from '@/components/profiles/RoleBadge.vue';
import AppButton from '@/components/ui/AppButton.vue';
import { contactEmail, lacksAffiliation } from '@/utils/adminUsers';
import { dateTime, dayMonthYear } from '@/utils/dates';
import AdminTable from '../AdminTable.vue';

/** Every account: how to reach it, what it may do, and when it last signed in. */
defineProps({ users: { type: Array, required: true } });
defineEmits(['edit']);
</script>
