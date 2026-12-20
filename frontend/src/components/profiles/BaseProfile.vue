<template>
  <EditAccountDialog v-if="editing" @close="editing = false" />

  <div v-if="profile" class="mx-auto max-w-[900px] text-fg sm:p-5">
    <div
      class="mb-6 flex items-center justify-between gap-3 rounded-2xl border-b-8 border-(--club-trim) bg-(--club-fill) px-5 py-4 text-(--club-ink)"
    >
      <h2 class="text-2xl font-bold">{{ title }}</h2>
      <HeroButton @click="handleLogout">Logout</HeroButton>
    </div>

    <AppCard class="mb-6">
      <ProfileField label="Username:">
        {{ profile.username || authStore.state.user?.username }}
      </ProfileField>
      <ProfileField label="Email:">{{ profile.email || '—' }}</ProfileField>
      <ProfileField label="Display Name:">
        {{ profile.display_name || '—' }}
      </ProfileField>
      <ProfileField label="Role:">
        <RoleBadge :role="profile.role" :label="roleLabel" />
      </ProfileField>
      <ProfileField label="Member Since:">{{ memberSince }}</ProfileField>
      <slot name="profile-fields" />
      <div class="mt-5 flex flex-wrap items-center gap-4">
        <AppButton variant="primary" @click="editing = true">
          Edit Profile
        </AppButton>
        <LiveUpdatesTeaser variant="light" />
      </div>
    </AppCard>

    <slot name="profile-sections" />

    <TeamChannelsCard />

    <AppNotice v-if="authStore.state.error" class="mt-6">
      {{ authStore.state.error }}
    </AppNotice>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { ask } from '@/composables/useMessages';
import AppButton from '@/components/ui/AppButton.vue';
import AppCard from '@/components/ui/AppCard.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import TeamChannelsCard from '@/components/notifications/TeamChannelsCard.vue';
import EditAccountDialog from './EditAccountDialog.vue';
import HeroButton from './HeroButton.vue';
import LiveUpdatesTeaser from './LiveUpdatesTeaser.vue';
import ProfileField from './ProfileField.vue';
import RoleBadge from './RoleBadge.vue';

/** The account itself, for admins and team managers; sections go in slots. */
defineProps({ title: { type: String, default: 'User Profile' } });
const emit = defineEmits(['logout']);

const authStore = useAuthStore();
const editing = ref(false);
const profile = computed(() => authStore.state.profile);

// A team manager with a whole club runs all its teams.
const roleLabel = computed(() =>
  profile.value.role === 'team-manager' && profile.value.club_id
    ? 'Club Manager'
    : null
);
const memberSince = computed(() =>
  profile.value.created_at
    ? new Date(profile.value.created_at).toLocaleDateString()
    : ''
);

const handleLogout = async () => {
  if (await ask({ title: 'Log out?', confirmText: 'Log out' })) {
    await authStore.logout();
    emit('logout');
  }
};
</script>
