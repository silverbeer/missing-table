<template>
  <!--
    Profile → App access (SB-1957): ask for the Android app or the iPhone
    beta; an admin approves. Android, once approved, is an install button
    here and in the footer. The iPhone beta goes through TestFlight, so it
    asks for the Apple Account email Apple will invite.
  -->
  <AppCard data-testid="app-access-card">
    <header>
      <h3 class="text-lg font-bold">App access</h3>
      <p class="text-sm text-fg-muted">
        Missing Table on your phone. An admin approves each request.
      </p>
    </header>

    <p
      v-if="loadFailed"
      class="mt-2 text-sm text-danger"
      data-testid="app-access-error"
    >
      Couldn't load your app access.
      <AppButton variant="quiet" @click="load">Retry</AppButton>
    </p>

    <ul v-else class="mt-3 divide-y divide-line">
      <li
        v-for="p in platforms"
        :key="p"
        class="flex flex-wrap items-center gap-x-3 gap-y-2 py-3"
        :data-testid="`app-access-${p}`"
        :data-state="rows[p].state"
      >
        <div class="min-w-0 flex-1 basis-[200px]">
          <span class="font-semibold">{{ PLATFORM_LABELS[p] }}</span>
          <span v-if="rows[p].text" class="block text-sm text-fg-muted">{{
            rows[p].text
          }}</span>
        </div>

        <AppButton
          v-if="p === 'android' && rows[p].state === 'has'"
          :disabled="downloading"
          data-testid="app-access-android-install"
          @click="installAndroid"
        >
          {{ downloading ? 'Preparing…' : 'Install' }}
        </AppButton>
        <AppButton
          v-else-if="rows[p].canRequest && !(p === 'ios' && iosFormOpen)"
          :disabled="!loaded || sending === p"
          :data-testid="`app-access-request-${p}`"
          @click="p === 'ios' ? openIosForm() : send('android')"
        >
          {{ sending === p ? 'Sending…' : 'Request' }}
        </AppButton>

        <form
          v-if="p === 'ios' && iosFormOpen"
          class="grid basis-full gap-2"
          data-testid="app-access-ios-form"
          @submit.prevent="send('ios')"
        >
          <label :for="emailId" class="text-sm text-fg-muted">
            Apple Account email (the one on your iPhone)
          </label>
          <AppInput
            :id="emailId"
            v-model="testflightEmail"
            type="email"
            required
            autocomplete="email"
            data-testid="app-access-ios-email"
          />
          <div class="flex items-center gap-4">
            <AppButton type="submit" :disabled="sending === 'ios'">
              {{ sending === 'ios' ? 'Sending…' : 'Send request' }}
            </AppButton>
            <AppButton variant="quiet" @click="iosFormOpen = false">
              Cancel
            </AppButton>
          </div>
        </form>
      </li>
    </ul>

    <p
      v-if="message"
      :class="[
        'mt-2 text-sm',
        messageIsError ? 'text-danger' : 'text-fg-muted',
      ]"
      role="status"
      data-testid="app-access-message"
    >
      {{ message }}
    </p>
  </AppCard>
</template>

<script setup>
import { computed, onMounted, ref, useId } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import AppButton from '@/components/ui/AppButton.vue';
import AppCard from '@/components/ui/AppCard.vue';
import AppInput from '@/components/ui/AppInput.vue';
import { PLATFORM_LABELS, appAccessRow } from '@/utils/appAccess';

const authStore = useAuthStore();
const platforms = ['android', 'ios'];
const summary = ref(null);
const loaded = ref(false);
const loadFailed = ref(false);
const sending = ref(null);
const message = ref('');
const messageIsError = ref(false);
const iosFormOpen = ref(false);
const testflightEmail = ref('');
const downloading = ref(false);
const emailId = `app-access-email-${useId()}`;

const rows = computed(() =>
  Object.fromEntries(platforms.map(p => [p, appAccessRow(summary.value, p)]))
);

async function load() {
  loadFailed.value = false;
  try {
    summary.value = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/app-access/me`
    );
    loaded.value = true;
  } catch {
    loadFailed.value = true;
  }
}

function openIosForm() {
  testflightEmail.value = authStore.state.profile?.email || '';
  iosFormOpen.value = true;
}

async function send(platform) {
  sending.value = platform;
  message.value = '';
  messageIsError.value = false;
  try {
    summary.value = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/app-access/requests`,
      {
        method: 'POST',
        body: JSON.stringify({
          platform,
          testflight_email: platform === 'ios' ? testflightEmail.value : null,
        }),
      }
    );
    iosFormOpen.value = false;
    message.value = 'Request sent. An admin will review it.';
  } catch (e) {
    messageIsError.value = true;
    message.value = e?.message || "Couldn't send your request. Try again.";
  } finally {
    sending.value = null;
  }
}

// Same short-lived link as the footer (SB-313).
async function installAndroid() {
  downloading.value = true;
  message.value = '';
  try {
    const res = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/android/apk-url`
    );
    if (!res?.download_url) throw new Error('no url');
    window.location.href = res.download_url;
  } catch {
    messageIsError.value = true;
    message.value = "The Android app isn't available right now.";
  } finally {
    downloading.value = false;
  }
}

onMounted(load);
</script>
