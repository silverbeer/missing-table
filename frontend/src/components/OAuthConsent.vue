<template>
  <section
    class="max-w-md mx-auto bg-card rounded-xl shadow-sm ring-1 ring-line p-6 text-fg"
    data-testid="oauth-consent"
  >
    <div v-if="status === 'loading'" class="text-center py-6">
      <div class="loading-spinner mx-auto"></div>
      <p class="mt-3 text-fg-muted">Checking the request…</p>
    </div>

    <div v-else-if="status === 'error'" data-testid="oauth-consent-error">
      <h1 class="text-xl font-bold mb-2">Can't connect</h1>
      <p class="text-fg-muted">{{ error }}</p>
    </div>

    <div v-else-if="status === 'redirecting'" class="text-center py-6">
      <p class="text-fg-muted">Returning to {{ clientName || 'the app' }}…</p>
    </div>

    <div v-else-if="status === 'ready'">
      <h1 class="text-xl font-bold mb-1" data-testid="oauth-consent-title">
        Connect {{ clientName }} to MissingTable
      </h1>
      <p class="text-sm text-fg-muted mb-5">
        Signed in as <strong>{{ username }}</strong
        >.
        <button
          type="button"
          class="underline"
          data-testid="oauth-consent-switch"
          @click="switchAccount"
        >
          Not you?
        </button>
      </p>

      <p class="mb-2">{{ clientName }} will be able to:</p>
      <ul class="list-disc pl-5 mb-4 space-y-1" data-testid="oauth-consent-can">
        <li>See scores, standings, schedules and team information</li>
        <li>See your team</li>
      </ul>
      <p class="mb-5 text-sm text-fg-muted">
        It can't change matches, teams or your account. You can disconnect it at
        any time from {{ clientName }}.
      </p>

      <p v-if="redirectHost" class="mb-5 text-sm text-fg-muted">
        You'll return to <strong>{{ redirectHost }}</strong
        >.
      </p>

      <div class="flex gap-3">
        <button
          type="button"
          class="flex-1 rounded-lg px-4 py-2 font-semibold bg-brand-500 text-white disabled:opacity-50"
          data-testid="oauth-consent-approve"
          :disabled="busy"
          @click="decide('approve')"
        >
          Allow
        </button>
        <button
          type="button"
          class="flex-1 rounded-lg px-4 py-2 font-semibold ring-1 ring-line disabled:opacity-50"
          data-testid="oauth-consent-deny"
          :disabled="busy"
          @click="decide('deny')"
        >
          Deny
        </button>
      </div>
    </div>
  </section>
</template>

<script setup>
/**
 * OAuth consent page (SB-1970): /oauth/consent?authorization_id=<id>.
 *
 * Supabase's OAuth 2.1 server sends a user here when a connector (Claude
 * Desktop, claude.ai) asks to act for them. App.vue shows the login modal
 * first when signed out, and returns here after sign-in. What the connector
 * may do is fixed server-side, whatever the role: mt-mcp caps OAuth tokens to
 * read/my/self (OAUTH_CAP) and RLS denies them on PostgREST.
 */
import { computed, onMounted, ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { supabaseConfig } from '@/config/supabase';
import {
  ConsentError,
  decideAuthorization,
  getAuthorizationDetails,
  safeRedirect,
} from '@/utils/oauthConsent';

const props = defineProps({
  // Injected in tests; the page reads it from the URL.
  authorizationId: {
    type: String,
    default: () =>
      typeof window === 'undefined'
        ? ''
        : new URLSearchParams(window.location.search).get('authorization_id') ||
          '',
  },
  navigate: {
    type: Function,
    default: url => window.location.assign(url),
  },
  fetchImpl: { type: Function, default: undefined },
});

const authStore = useAuthStore();
const status = ref('loading');
const error = ref('');
const busy = ref(false);
const details = ref(null);

const clientName = computed(() => details.value?.client?.name || 'An app');
const username = computed(
  () =>
    authStore.state.profile?.username || authStore.state.user?.username || 'you'
);
const redirectHost = computed(() => {
  const url = safeRedirect(details.value?.redirect_uri);
  return url ? new URL(url).host : '';
});

async function accessToken() {
  if (authStore.isTokenExpiringSoon?.()) {
    await authStore.refreshSession();
  }
  return (
    authStore.state.session?.access_token || localStorage.getItem('auth_token')
  );
}

async function options() {
  return {
    supabaseUrl: supabaseConfig.url,
    anonKey: supabaseConfig.anonKey,
    token: await accessToken(),
    ...(props.fetchImpl ? { fetchImpl: props.fetchImpl } : {}),
  };
}

function fail(err) {
  if (
    err instanceof ConsentError &&
    (err.status === 404 || err.status === 410)
  ) {
    error.value =
      'This request has expired or was already answered. Start again from the app.';
  } else {
    error.value = err?.message || 'Something went wrong.';
  }
  status.value = 'error';
}

function goBack(url) {
  const safe = safeRedirect(url);
  if (!safe) {
    fail(new Error('The app sent an invalid return address.'));
    return;
  }
  status.value = 'redirecting';
  props.navigate(safe);
}

async function load() {
  if (!props.authorizationId) {
    fail(new Error('This link is missing its authorization request.'));
    return;
  }
  try {
    const data = await getAuthorizationDetails(
      props.authorizationId,
      await options()
    );
    details.value = data;
    // Already approved for this client: Supabase sends only where to go back.
    if (!data.authorization_id && data.redirect_url) {
      goBack(data.redirect_url);
      return;
    }
    status.value = 'ready';
  } catch (err) {
    fail(err);
  }
}

async function decide(action) {
  busy.value = true;
  try {
    const data = await decideAuthorization(
      props.authorizationId,
      action,
      await options()
    );
    goBack(data.redirect_url);
  } catch (err) {
    fail(err);
  } finally {
    busy.value = false;
  }
}

async function switchAccount() {
  // Sign out, then come back here to sign in as someone else.
  const back = window.location.pathname + window.location.search;
  await authStore.logout();
  props.navigate(back);
}

onMounted(load);
</script>
