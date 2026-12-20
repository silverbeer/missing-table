<template>
  <li class="flex flex-wrap items-center gap-4 py-4" data-testid="user-row">
    <span
      class="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-brand-600 font-bold text-white"
      aria-hidden="true"
    >
      {{ initials(user.display_name || user.username || user.email) }}
    </span>
    <div class="min-w-0 flex-1 basis-48 space-y-1 text-sm text-fg-muted">
      <h4 class="text-base font-semibold text-fg">
        {{ user.display_name || user.username || 'No name' }}
      </h4>
      <p v-if="user.username">@{{ user.username }}</p>
      <p v-if="user.email" class="break-all">{{ user.email }}</p>
      <p v-if="!user.username && !user.email">No contact info</p>
      <RoleBadge :role="user.role" />
      <p v-if="user.team">Team: {{ user.team.name }}</p>
      <p v-if="user.created_at">Joined: {{ joined }}</p>
    </div>
    <div class="flex items-center gap-2">
      <AppSelect
        :model-value="user.role"
        :aria-label="`Role of ${user.username || user.display_name}`"
        @update:model-value="role => emit('role', role)"
      >
        <option v-for="[role, name] in roles" :key="role" :value="role">
          {{ name }}
        </option>
      </AppSelect>
      <AppButton @click="emit('edit')">Edit</AppButton>
    </div>
  </li>
</template>

<script setup>
import { computed } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { initials } from '@/utils/initials';
import RoleBadge from './RoleBadge.vue';

const ROLES = [
  ['team-fan', 'Team Fan'],
  ['team-player', 'Team Player'],
  ['team-manager', 'Team Manager'],
  ['admin', 'Admin'],
];

/** One account in the admin's list: who it is, its role, and Edit. */
const props = defineProps({ user: { type: Object, required: true } });
const emit = defineEmits(['edit', 'role']);

// A role not offered here, such as club_manager, still shows as what it is.
const roles = computed(() =>
  ROLES.some(([role]) => role === props.user.role)
    ? ROLES
    : [[props.user.role, props.user.role], ...ROLES]
);
const joined = computed(() =>
  new Date(props.user.created_at).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
);
</script>
