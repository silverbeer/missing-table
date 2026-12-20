<template>
  <!-- Public invite request form (SB-2001). Logged-out page: the copy says
       HG / AD, never the league's own words. Rules in
       utils/inviteRequestForm.js. -->
  <div>
    <form
      class="space-y-4"
      novalidate
      data-testid="invite-request-form"
      @submit.prevent="submit"
    >
      <AppField label="Email" for="invite-email">
        <AppInput
          id="invite-email"
          v-model="form.email"
          type="email"
          required
          placeholder="your@email.com"
        />
      </AppField>
      <AppField label="Name" for="invite-name">
        <AppInput
          id="invite-name"
          v-model="form.name"
          type="text"
          required
          placeholder="Your name"
        />
      </AppField>

      <fieldset>
        <legend :class="labelClass">I am a</legend>
        <div class="flex gap-2" data-testid="invite-role">
          <AppChip
            v-for="r in REQUEST_ROLES"
            :key="r.value"
            :data-role="r.value"
            :selected="form.requester_role === r.value"
            class="flex-1"
            @click="form.requester_role = r.value"
          >
            {{ r.label }}
          </AppChip>
        </div>
      </fieldset>

      <AppField label="Team/Club" for="invite-team">
        <AppInput
          id="invite-team"
          v-model="form.team"
          type="text"
          required
          data-testid="invite-team"
          placeholder="Your team or club name"
        />
      </AppField>

      <template v-if="form.requester_role">
        <div class="grid grid-cols-2 gap-3">
          <AppField
            :label="isPlayer ? 'Age group' : 'Age group (optional)'"
            for="invite-age"
          >
            <AppSelect
              id="invite-age"
              v-model="form.age_group"
              class="w-full"
              data-testid="invite-age-group"
            >
              <option value="">{{ isPlayer ? 'Choose' : 'Any' }}</option>
              <option v-for="ag in REQUEST_AGE_GROUPS" :key="ag" :value="ag">
                {{ ag }}
              </option>
            </AppSelect>
          </AppField>
          <fieldset>
            <legend :class="labelClass">
              Level<span v-if="!isPlayer"> (optional)</span>
            </legend>
            <div class="flex gap-2" data-testid="invite-level">
              <AppChip
                v-for="l in REQUEST_LEVELS"
                :key="l.value"
                :data-level="l.value"
                :selected="form.team_level === l.value"
                class="flex-1"
                @click="toggleLevel(l.value)"
              >
                {{ l.label }}
              </AppChip>
            </div>
          </fieldset>
        </div>
        <p
          v-if="!isPlayer"
          class="-mt-2 text-xs text-fg-muted"
          data-testid="invite-fan-hint"
        >
          Pick an age group if you follow one team.
        </p>
        <AppField v-if="isPlayer" label="Shirt number" for="invite-number">
          <AppInput
            id="invite-number"
            v-model="form.jersey_number"
            type="number"
            inputmode="numeric"
            min="0"
            max="99"
            data-testid="invite-jersey"
            placeholder="e.g. 7"
          />
        </AppField>
      </template>

      <AppField label="Why do you want to join?" for="invite-reason">
        <AppInput
          id="invite-reason"
          multiline
          v-model="form.reason"
          rows="3"
          placeholder="Tell us about your interest in Missing Table"
        />
      </AppField>
      <label class="flex items-center gap-2 text-sm text-fg">
        <input
          v-model="form.wants_ios_beta"
          type="checkbox"
          data-testid="invite-ios-beta"
          class="h-4 w-4 rounded-sm border-line bg-surface-alt text-brand-600 focus:ring-brand-500"
        />
        Get the iPhone beta
      </label>
      <!-- SB-1957: the Android app, which an admin enables. -->
      <label class="flex items-center gap-2 text-sm text-fg">
        <input
          v-model="form.wants_android"
          type="checkbox"
          data-testid="invite-android"
          class="h-4 w-4 rounded-sm border-line bg-surface-alt text-brand-600 focus:ring-brand-500"
        />
        Get the Android app
      </label>
      <!-- Honeypot field - hidden from humans, bots will fill it -->
      <div style="position: absolute; left: -9999px" aria-hidden="true">
        <input
          v-model="form.website"
          type="text"
          name="website"
          tabindex="-1"
          autocomplete="off"
        />
      </div>
      <div class="flex gap-3">
        <AppButton
          type="submit"
          variant="primary"
          class="flex-1"
          :disabled="submitting"
          data-testid="invite-submit"
        >
          {{ submitting ? 'Submitting...' : 'Submit Request' }}
        </AppButton>
        <AppButton variant="quiet" @click="emit('cancel')">Cancel</AppButton>
      </div>
    </form>
    <AppNotice
      v-if="message"
      class="mt-4"
      :tone="success ? 'success' : 'danger'"
      data-testid="invite-request-message"
    >
      {{ message }}
    </AppNotice>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import AppButton from './ui/AppButton.vue';
import AppChip from './ui/AppChip.vue';
import AppField from './ui/AppField.vue';
import AppInput from './ui/AppInput.vue';
import AppNotice from './ui/AppNotice.vue';
import AppSelect from './ui/AppSelect.vue';
import { getApiBaseUrl } from '../config/api';
import { errorMessage } from '../utils/apiError';
import { recordInviteRequest } from '../faro';
import {
  REQUEST_AGE_GROUPS,
  REQUEST_LEVELS,
  REQUEST_ROLES,
  emptyInviteRequest,
  inviteRequestError,
  inviteRequestPayload,
} from '../utils/inviteRequestForm';

const emit = defineEmits(['cancel']);

const FAILED = 'Failed to submit request. Please try again.';

const form = ref(emptyInviteRequest());
const submitting = ref(false);
const message = ref('');
const success = ref(false);

const isPlayer = computed(() => form.value.requester_role === 'player');

const labelClass = 'block text-sm font-semibold text-fg mb-1';
// A fan's level is optional, so a second tap clears it.
const toggleLevel = value => {
  form.value.team_level = form.value.team_level === value ? '' : value;
};

const fail = text => {
  success.value = false;
  message.value = text;
};

const submit = async () => {
  if (!form.value.email.trim() || !form.value.name.trim()) {
    fail('Enter your email and name.');
    return;
  }
  const problem = inviteRequestError(form.value);
  if (problem) {
    fail(problem);
    return;
  }
  submitting.value = true;
  message.value = '';
  try {
    const response = await fetch(`${getApiBaseUrl()}/api/invite-requests`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(inviteRequestPayload(form.value)),
    });
    const data = await response.json().catch(() => null);
    if (response.ok && data?.success) {
      success.value = true;
      message.value = data.message;
      recordInviteRequest(true);
      form.value = emptyInviteRequest();
    } else {
      fail(errorMessage(data, FAILED));
      recordInviteRequest(false);
    }
  } catch {
    fail(FAILED);
    recordInviteRequest(false);
  } finally {
    submitting.value = false;
  }
};
</script>
