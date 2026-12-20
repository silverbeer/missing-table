<template>
  <AppDialog
    :title="user.username"
    data-testid="user-editor"
    @close="emit('close')"
  >
    <p class="text-sm text-fg-muted">
      {{ user.display_name || 'No display name' }}
    </p>

    <AppField
      label="Email"
      :for="`${uid}-email`"
      hint="Where password resets and invites go. Clearing it removes the address."
    >
      <AppInput
        :id="`${uid}-email`"
        v-model="form.email"
        type="email"
        placeholder="Not set"
        data-testid="edit-email"
      />
    </AppField>

    <AppField label="Role" :for="`${uid}-role`">
      <AppSelect
        :id="`${uid}-role`"
        v-model="form.role"
        class="w-full"
        data-testid="edit-role"
      >
        <option v-for="role in ROLE_OPTIONS" :key="role" :value="role">
          {{ role }}
        </option>
      </AppSelect>
    </AppField>

    <!-- An age group belongs to a team; a new team starts with none picked. -->
    <AppField label="Team" :for="`${uid}-team`">
      <TeamCombobox
        v-model="form.team_id"
        :input-id="`${uid}-team`"
        :teams="teams"
        label="Team"
        clear-label="No team"
        data-testid="edit-team"
        @change="form.assigned_age_group_id = null"
      />
    </AppField>

    <!-- A fan's "my team" is a team at one age group (SB-1543). -->
    <AppField label="Age group" :for="`${uid}-age-group`">
      <AppSelect
        :id="`${uid}-age-group`"
        v-model="form.assigned_age_group_id"
        class="w-full"
        data-testid="edit-age-group"
        :disabled="!form.team_id"
      >
        <option :value="null">— none —</option>
        <option v-for="group in ageGroups" :key="group.id" :value="group.id">
          {{ group.name }}
        </option>
      </AppSelect>
    </AppField>

    <AppField label="Club" :for="`${uid}-club`">
      <ClubCombobox
        v-model="form.club_id"
        :input-id="`${uid}-club`"
        :clubs="clubs"
        label="Club"
        clear-label="No club"
        data-testid="edit-club"
      />
    </AppField>

    <!-- Who gets the Android app is an admin's call, one family at a time, not
         the browser's (SB-1460). -->
    <div>
      <AppCheck v-model="form.android_user" data-testid="edit-android-user">
        Android user
      </AppCheck>
      <p class="text-xs text-fg-muted">
        Shows the "Install the Android app" link when they sign in on the web.
      </p>
    </div>

    <AppNotice v-if="error" data-testid="save-error">{{ error }}</AppNotice>

    <!-- Away from Save, behind its own confirmation: some of what it removes
         (squad history) cannot be reconstructed (SB-1132). -->
    <template #footer>
      <AppButton
        variant="quiet"
        class="mr-auto"
        data-testid="delete-user"
        :disabled="saving"
        @click="emit('delete')"
      >
        Delete this account
      </AppButton>
      <AppButton @click="emit('close')">Cancel</AppButton>
      <AppButton
        variant="primary"
        data-testid="save-user"
        :disabled="saving || !changes"
        @click="save"
      >
        {{ saving ? 'Saving…' : 'Save' }}
      </AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { computed, onMounted, reactive, ref, useId } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import ClubCombobox from '@/components/ui/ClubCombobox.vue';
import TeamCombobox from '@/components/ui/TeamCombobox.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { ROLE_OPTIONS, userChanges, userForm } from '@/utils/adminUsers';

/** Change what an account may do, where it belongs and how to reach it. */
const props = defineProps({ user: { type: Object, required: true } });
const emit = defineEmits(['close', 'saved', 'delete']);

const authStore = useAuthStore();
const uid = useId();
const form = reactive(userForm(props.user));
const changes = computed(() => userChanges(props.user, form));
const saving = ref(false);
const error = ref('');

const teams = ref([]);
const clubs = ref([]);
// A team's age groups are the ones it is registered in.
const ageGroups = computed(
  () => teams.value.find(team => team.id === form.team_id)?.age_groups || []
);

const request = (path, options) =>
  authStore.apiRequest(`${getApiBaseUrl()}/api${path}`, options);
const byName = rows =>
  [...(rows || [])].sort((a, b) => (a.name || '').localeCompare(b.name || ''));

onMounted(async () => {
  try {
    const [teamRows, clubRows] = await Promise.all([
      request('/teams'),
      request('/clubs'),
    ]);
    teams.value = byName(teamRows);
    clubs.value = byName(clubRows);
  } catch (err) {
    error.value = err.message || 'Failed to load teams and clubs';
  }
});

const save = async () => {
  saving.value = true;
  error.value = '';
  try {
    await request(`/admin/users/${props.user.id}`, {
      method: 'PATCH',
      body: JSON.stringify(changes.value),
    });
    emit('saved');
  } catch (err) {
    // A refusal (last admin, own role) is the sentence the admin must read.
    error.value = err.message || 'Failed to save';
  } finally {
    saving.value = false;
  }
};
</script>
