<template>
  <!--
    Profile → App access (SB-1957): ask for the Android app or the iPhone
    beta; an admin approves. Android, once approved, is an install button
    here and in the footer. The iPhone beta goes through TestFlight, so it
    asks for the Apple Account email Apple will invite.
  -->
  <section class="access-card" data-testid="app-access-card">
    <header>
      <h3>App access</h3>
      <p class="help">
        Missing Table on your phone. An admin approves each request.
      </p>
    </header>

    <p v-if="loadFailed" class="help is-error" data-testid="app-access-error">
      Couldn't load your app access.
      <button type="button" class="link-button" @click="load">Retry</button>
    </p>

    <ul v-else class="rows">
      <li
        v-for="p in platforms"
        :key="p"
        class="row"
        :data-testid="`app-access-${p}`"
        :data-state="rows[p].state"
      >
        <div class="row-main">
          <span class="row-title">{{ PLATFORM_LABELS[p] }}</span>
          <span v-if="rows[p].text" class="help">{{ rows[p].text }}</span>
        </div>

        <button
          v-if="p === 'android' && rows[p].state === 'has'"
          type="button"
          class="action"
          :disabled="downloading"
          data-testid="app-access-android-install"
          @click="installAndroid"
        >
          {{ downloading ? 'Preparing…' : 'Install' }}
        </button>
        <button
          v-else-if="rows[p].canRequest && !(p === 'ios' && iosFormOpen)"
          type="button"
          class="action"
          :disabled="!loaded || sending === p"
          :data-testid="`app-access-request-${p}`"
          @click="p === 'ios' ? openIosForm() : send('android')"
        >
          {{ sending === p ? 'Sending…' : 'Request' }}
        </button>

        <form
          v-if="p === 'ios' && iosFormOpen"
          class="ios-form"
          data-testid="app-access-ios-form"
          @submit.prevent="send('ios')"
        >
          <label :for="emailId" class="help">
            Apple Account email (the one on your iPhone)
          </label>
          <input
            :id="emailId"
            v-model="testflightEmail"
            type="email"
            required
            autocomplete="email"
            data-testid="app-access-ios-email"
          />
          <div class="form-actions">
            <button type="submit" class="action" :disabled="sending === 'ios'">
              {{ sending === 'ios' ? 'Sending…' : 'Send request' }}
            </button>
            <button
              type="button"
              class="link-button"
              @click="iosFormOpen = false"
            >
              Cancel
            </button>
          </div>
        </form>
      </li>
    </ul>

    <p
      v-if="message"
      class="help"
      :class="{ 'is-error': messageIsError }"
      role="status"
      data-testid="app-access-message"
    >
      {{ message }}
    </p>
  </section>
</template>

<script setup>
import { computed, onMounted, ref, useId } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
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

<style scoped>
.access-card {
  background: rgb(var(--color-card));
  border: 1px solid rgb(var(--color-line));
  border-radius: 12px;
  padding: 20px;
  margin-top: 24px;
}

h3 {
  margin: 0 0 4px;
  font-size: 18px;
  font-weight: 700;
  color: rgb(var(--color-fg));
}

.help {
  display: block;
  margin: 0;
  font-size: 13px;
  line-height: 1.4;
  color: rgb(var(--color-fg-muted));
}

.help.is-error {
  color: #b91c1c;
  margin-top: 8px;
}

.rows {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  padding: 10px 0;
  border-bottom: 1px solid rgb(var(--color-line));
}

.row:last-child {
  border-bottom: none;
}

.row-main {
  flex: 1 1 200px;
  min-width: 0;
}

.row-title {
  font-weight: 600;
  color: rgb(var(--color-fg));
}

.action {
  min-height: 40px;
  padding: 0 16px;
  border-radius: 8px;
  border: 1px solid rgb(var(--color-line));
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
  font-weight: 600;
  cursor: pointer;
}

.action:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.ios-form {
  flex-basis: 100%;
  display: grid;
  gap: 6px;
}

.ios-form input {
  min-height: 40px;
  padding: 0 10px;
  border: 1px solid rgb(var(--color-line));
  border-radius: 8px;
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
  font-size: 16px;
}

.form-actions {
  display: flex;
  align-items: center;
  gap: 16px;
}

.link-button {
  background: none;
  border: none;
  padding: 8px 0;
  color: #2563eb;
  font-weight: 600;
  cursor: pointer;
}
</style>
