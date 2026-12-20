<template>
  <BaseProfile title="Administrator Dashboard" @logout="emit('logout')">
    <template #profile-fields>
      <ProfileField label="Admin Level:">Super Administrator</ProfileField>
      <ProfileField label="Permissions:">Full System Access</ProfileField>
    </template>

    <template #profile-sections>
      <ProfileSection title="Administrative Functions">
        <div class="grid gap-4 sm:grid-cols-2">
          <ActionTile
            icon="👥"
            title="User Management"
            data-testid="toggle-users"
            @click="showUsers = !showUsers"
          >
            Manage user roles and permissions
          </ActionTile>
          <ActionTile
            icon="⚙️"
            title="System Administration"
            data-testid="open-admin"
            @click="emit('switch-tab', 'admin')"
          >
            Manage teams, matches, and leagues
          </ActionTile>
        </div>
      </ProfileSection>

      <ProfileSection
        v-if="showUsers"
        title="User Management"
        data-testid="user-management"
      >
        <template #action>
          <AppButton variant="quiet" @click="showUsers = false">
            Close
          </AppButton>
        </template>
        <AppNotice v-if="error" class="mb-4">{{ error }}</AppNotice>
        <EmptyState v-if="!users && !error" role="status">
          Loading users...
        </EmptyState>
        <ul v-else class="divide-y divide-line">
          <UserRow
            v-for="user in users"
            :key="user.id"
            :user="user"
            @edit="editing = user"
            @role="role => updateRole(user, role)"
          />
        </ul>
      </ProfileSection>

      <EditUserDialog
        v-if="editing"
        :user="editing"
        @close="editing = null"
        @saved="fetchUsers"
      />

      <ProfileSection title="Quick Statistics">
        <div class="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <StatTile label="Total Users" :value="users?.length ?? '—'" />
          <StatTile label="Administrators" :value="count('admin')" />
          <StatTile label="Team Managers" :value="count('team-manager')" />
          <StatTile label="Players" :value="count('team-player')" />
        </div>
      </ProfileSection>
    </template>
  </BaseProfile>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { hasAnyRole } from '@/utils/roles';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import ActionTile from './ActionTile.vue';
import BaseProfile from './BaseProfile.vue';
import EditUserDialog from './EditUserDialog.vue';
import ProfileField from './ProfileField.vue';
import ProfileSection from './ProfileSection.vue';
import StatTile from './StatTile.vue';
import UserRow from './UserRow.vue';

const emit = defineEmits(['logout', 'switch-tab']);

const authStore = useAuthStore();
const users = ref(null); // null until loaded
const error = ref('');
const showUsers = ref(false);
const editing = ref(null);

const count = role =>
  users.value?.filter(u => hasAnyRole([role], u.role)).length ?? '—';

const fetchUsers = async () => {
  error.value = '';
  try {
    users.value = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/auth/users`
    );
  } catch (err) {
    console.error('Error fetching users:', err);
    error.value = 'Failed to load users';
  }
};

const updateRole = async (user, role) => {
  try {
    await authStore.apiRequest(`${getApiBaseUrl()}/api/auth/users/role`, {
      method: 'PUT',
      body: JSON.stringify({ user_id: user.id, role }),
    });
    await fetchUsers();
  } catch (err) {
    console.error('Error updating user role:', err);
    error.value = 'Failed to update user role';
  }
};

onMounted(fetchUsers);
</script>
