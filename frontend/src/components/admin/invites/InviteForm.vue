<template>
  <AppNotice
    v-if="linkedRequest"
    tone="info"
    class="mb-4"
    data-testid="invite-from-request-banner"
  >
    Approving {{ linkedRequest.name }} ({{ linkedRequest.email }}): pick the
    invite type and club/team, then create the invite. Creating it approves the
    request and emails them the invite.
    <AppButton
      variant="quiet"
      data-testid="invite-from-request-unlink"
      @click="unlink"
    >
      Don't link
    </AppButton>
  </AppNotice>

  <form
    class="grid max-w-3xl gap-4 sm:grid-cols-2"
    data-testid="create-invite-form"
    @submit.prevent="create"
  >
    <AppField label="Invite Type" :for="`${uid}-type`" class="sm:col-span-2">
      <AppSelect
        :id="`${uid}-type`"
        v-model="form.inviteType"
        required
        class="w-full"
        data-testid="invite-type-select"
      >
        <option value="">Select type...</option>
        <option v-for="t in inviteTypes" :key="t.value" :value="t.value">
          {{ t.label }}
        </option>
      </AppSelect>
    </AppField>

    <AppField
      v-if="isClubInvite(form.inviteType)"
      label="Club"
      :for="`${uid}-club`"
      class="sm:col-span-2"
    >
      <ClubCombobox
        v-model="form.clubId"
        :input-id="`${uid}-club`"
        :clubs="clubs"
        label="Club"
        required
        data-testid="invite-club-select"
      />
    </AppField>
    <template v-else-if="form.inviteType">
      <AppField label="Team" :for="`${uid}-team`">
        <TeamCombobox
          v-model="form.teamId"
          :input-id="`${uid}-team`"
          :teams="teams"
          label="Team"
          required
          data-testid="invite-team-select"
        />
      </AppField>
      <AppField label="Age Group" :for="`${uid}-age-group`">
        <AppSelect
          :id="`${uid}-age-group`"
          v-model="form.ageGroupId"
          required
          class="w-full"
          data-testid="invite-age-group-select"
        >
          <option value="">Select age group...</option>
          <option v-for="group in ageGroups" :key="group.id" :value="group.id">
            {{ group.name }}
          </option>
        </AppSelect>
      </AppField>
    </template>

    <template v-if="form.inviteType === 'team_player'">
      <AppField
        label="Shirt Number"
        optional
        :for="`${uid}-number`"
        hint="The player must already be in the squad with this number — when they accept the invite, their account claims that squad spot."
      >
        <AppInput
          :id="`${uid}-number`"
          v-model="form.jerseyNumber"
          type="number"
          min="1"
          max="99"
          placeholder="e.g., 10"
          data-testid="invite-jersey-number-input"
        />
      </AppField>
      <AppField
        label="Season"
        :for="`${uid}-season`"
        hint="The season whose squad spot the invite claims."
      >
        <AppSelect
          :id="`${uid}-season`"
          v-model="form.seasonId"
          class="w-full"
          data-testid="invite-season-select"
        >
          <option :value="null">Current season (default)</option>
          <option v-for="season in seasons" :key="season.id" :value="season.id">
            {{ season.name }}
          </option>
        </AppSelect>
      </AppField>
    </template>

    <AppField
      label="Email"
      optional
      :for="`${uid}-email`"
      hint="If provided, the invite link will be auto-emailed to this address once the invite is created."
    >
      <AppInput
        :id="`${uid}-email`"
        v-model="form.email"
        type="email"
        placeholder="Pre-fill email for recipient"
        data-testid="invite-email-input"
      />
    </AppField>
    <AppField
      label="Note"
      optional
      :for="`${uid}-note`"
      hint="Personal reminder — visible only to you, not sent to the recipient."
    >
      <AppInput
        :id="`${uid}-note`"
        v-model="form.note"
        maxlength="500"
        placeholder="Who is this invite for? e.g., John Smith - U13 coach"
        data-testid="invite-note-input"
      />
    </AppField>

    <template v-if="isAdmin">
      <div data-testid="invite-ios-beta-section">
        <AppCheck v-model="form.iosBeta" data-testid="invite-ios-beta-checkbox">
          iPhone beta
        </AppCheck>
        <p class="text-xs text-fg-muted">
          Adds them to the TestFlight beta — Apple emails them an invitation to
          install the iPhone app.
        </p>
        <AppField
          v-if="form.iosBeta"
          label="TestFlight email"
          :for="`${uid}-testflight`"
          hint="The Apple Account email on their iPhone — often not the same as the invite email. Leave blank to use the invite email."
          class="mt-3"
        >
          <AppInput
            :id="`${uid}-testflight`"
            v-model="form.testflightEmail"
            type="email"
            :required="!form.email"
            :placeholder="form.email || 'Their Apple Account email'"
            data-testid="invite-testflight-email-input"
          />
        </AppField>
      </div>
      <!-- Signing up with the invite marks the account an Android user, so the
           install link appears (SB-1957). -->
      <div data-testid="invite-android-section">
        <AppCheck
          v-model="form.androidUser"
          data-testid="invite-android-checkbox"
        >
          Android app
        </AppCheck>
        <p class="text-xs text-fg-muted">
          They get the "Install the Android app" link once they sign up.
        </p>
      </div>
    </template>

    <AppNotice v-if="error" class="sm:col-span-2">{{ error }}</AppNotice>
    <AppButton
      type="submit"
      variant="primary"
      :disabled="saving"
      class="sm:col-span-2 sm:justify-self-start"
      data-testid="create-invite-submit"
    >
      {{ saving ? 'Creating...' : 'Create Invite' }}
    </AppButton>
  </form>
</template>

<script setup>
import { computed, ref, useId, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import ClubCombobox from '@/components/ui/ClubCombobox.vue';
import TeamCombobox from '@/components/ui/TeamCombobox.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import {
  emptyInviteForm,
  inviteRequest,
  inviteTypesFor,
  isClubInvite,
} from '@/utils/invites';

/** Create an invitation, from scratch or to answer a request (SB-1312). */
const props = defineProps({
  teams: { type: Array, default: () => [] },
  clubs: { type: Array, default: () => [] },
  ageGroups: { type: Array, default: () => [] },
  seasons: { type: Array, default: () => [] },
  // { request: {id, name, email}, form }
  prefill: { type: Object, default: null },
});
const emit = defineEmits(['created', 'unlinked']);

const authStore = useAuthStore();
const isAdmin = computed(() => authStore.userRole.value === 'admin');
const inviteTypes = computed(() => inviteTypesFor(authStore.userRole.value));
const uid = useId();

const form = ref(emptyInviteForm());
const linkedRequest = ref(null);
const saving = ref(false);
const error = ref('');

watch(
  () => props.prefill,
  prefill => {
    if (!prefill) return;
    form.value = { ...form.value, ...prefill.form };
    // A type this role cannot send is left for them to choose.
    if (!inviteTypes.value.some(t => t.value === form.value.inviteType)) {
      form.value.inviteType = '';
    }
    linkedRequest.value = prefill.request;
  },
  { immediate: true }
);

const unlink = () => {
  linkedRequest.value = null;
  emit('unlinked');
};

const create = async () => {
  saving.value = true;
  error.value = '';
  try {
    const { path, body } = inviteRequest(form.value, {
      role: authStore.userRole.value,
      requestId: linkedRequest.value?.id,
    });
    const invite = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/invites${path}`,
      { method: 'POST', body: JSON.stringify(body) }
    );
    if (linkedRequest.value) unlink();
    form.value = emptyInviteForm();
    emit('created', invite);
  } catch (err) {
    console.error('Error creating invite:', err);
    error.value = `Failed to create invite: ${err.message}`;
  } finally {
    saving.value = false;
  }
};
</script>
