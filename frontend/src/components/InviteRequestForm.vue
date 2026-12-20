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
      <div>
        <label for="invite-email" :class="labelClass">Email</label>
        <input
          id="invite-email"
          v-model="form.email"
          type="email"
          required
          :class="inputClass"
          placeholder="your@email.com"
        />
      </div>
      <div>
        <label for="invite-name" :class="labelClass">Name</label>
        <input
          id="invite-name"
          v-model="form.name"
          type="text"
          required
          :class="inputClass"
          placeholder="Your name"
        />
      </div>

      <fieldset>
        <legend :class="labelClass">I am a</legend>
        <div class="flex gap-2" data-testid="invite-role">
          <button
            v-for="r in REQUEST_ROLES"
            :key="r.value"
            type="button"
            :data-role="r.value"
            :aria-pressed="form.requester_role === r.value ? 'true' : 'false'"
            :class="choiceClass(form.requester_role === r.value)"
            @click="form.requester_role = r.value"
          >
            {{ r.label }}
          </button>
        </div>
      </fieldset>

      <div>
        <label for="invite-team" :class="labelClass">Team/Club</label>
        <input
          id="invite-team"
          v-model="form.team"
          type="text"
          required
          data-testid="invite-team"
          :class="inputClass"
          placeholder="Your team or club name"
        />
      </div>

      <template v-if="form.requester_role">
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label for="invite-age" :class="labelClass">
              Age group<span v-if="!isPlayer"> (optional)</span>
            </label>
            <select
              id="invite-age"
              v-model="form.age_group"
              data-testid="invite-age-group"
              :class="inputClass"
            >
              <option value="">{{ isPlayer ? 'Choose' : 'Any' }}</option>
              <option v-for="ag in REQUEST_AGE_GROUPS" :key="ag" :value="ag">
                {{ ag }}
              </option>
            </select>
          </div>
          <fieldset>
            <legend :class="labelClass">
              Level<span v-if="!isPlayer"> (optional)</span>
            </legend>
            <div class="flex gap-2" data-testid="invite-level">
              <button
                v-for="l in REQUEST_LEVELS"
                :key="l.value"
                type="button"
                :data-level="l.value"
                :aria-pressed="form.team_level === l.value ? 'true' : 'false'"
                :class="choiceClass(form.team_level === l.value)"
                @click="toggleLevel(l.value)"
              >
                {{ l.label }}
              </button>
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
        <div v-if="isPlayer">
          <label for="invite-number" :class="labelClass">Shirt number</label>
          <input
            id="invite-number"
            v-model="form.jersey_number"
            type="number"
            inputmode="numeric"
            min="0"
            max="99"
            data-testid="invite-jersey"
            :class="inputClass"
            placeholder="e.g. 7"
          />
        </div>
      </template>

      <div>
        <label for="invite-reason" :class="labelClass"
          >Why do you want to join?</label
        >
        <textarea
          id="invite-reason"
          v-model="form.reason"
          rows="3"
          :class="inputClass"
          placeholder="Tell us about your interest in Missing Table"
        ></textarea>
      </div>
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
        <button
          type="submit"
          :disabled="submitting"
          data-testid="invite-submit"
          class="flex-1 bg-brand-600 text-white py-2 rounded-md font-semibold hover:bg-brand-700 dark:bg-brand-500 dark:hover:bg-brand-400 transition-colors disabled:opacity-50"
        >
          {{ submitting ? 'Submitting...' : 'Submit Request' }}
        </button>
        <button
          type="button"
          class="px-4 py-2 text-fg-muted hover:text-fg"
          @click="emit('cancel')"
        >
          Cancel
        </button>
      </div>
    </form>
    <div
      v-if="message"
      data-testid="invite-request-message"
      :class="[
        'mt-4 p-3 rounded-md text-sm',
        success
          ? 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-200'
          : 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200',
      ]"
    >
      {{ message }}
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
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

// Theme tokens: the light-only grays went dim in dark mode (SB-2011).
const labelClass = 'block text-sm font-semibold text-fg mb-1';
const inputClass =
  'w-full px-3 py-2 bg-surface-alt text-fg placeholder:text-fg-muted border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500 focus:border-brand-500';
const choiceClass = active => [
  'flex-1 px-3 py-2 rounded-md border text-sm font-semibold focus:outline-hidden focus-visible:ring-2 focus-visible:ring-brand-500',
  active
    ? 'bg-brand-600 border-brand-600 text-white shadow-xs dark:bg-brand-500 dark:border-brand-500'
    : 'bg-surface-alt border-line text-fg hover:border-brand-400',
];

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
