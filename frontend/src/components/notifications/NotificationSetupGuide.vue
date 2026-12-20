<template>
  <!-- A sheet within a thumb's reach on a phone, a dialog on a wide screen. -->
  <ModalOverlay
    v-if="guideOpen"
    :label="heading"
    align="end"
    max-width="max-w-[480px]"
    @close="onClose"
  >
    <div
      class="p-5 pb-[calc(env(safe-area-inset-bottom,0px)+20px)] text-fg"
      data-testid="notification-setup-guide"
    >
      <h2 class="mb-1 text-xl font-extrabold">{{ heading }}</h2>
      <p class="text-sm text-fg-muted">{{ subheading }}</p>

      <!-- Progress checklist: all three steps, always, so the user can see
             how far the whole job goes rather than discovering it one wall
             at a time. -->
      <ol
        class="my-4 divide-y divide-line overflow-hidden rounded-xl border border-line"
        data-testid="setup-checklist"
      >
        <li
          v-for="(step, i) in steps"
          :key="step.key"
          :class="[
            'flex items-center gap-2.5 px-3 py-2.5 text-sm',
            isCurrent(step) && 'bg-brand-400/10 font-bold',
            step.done && 'text-fg-muted',
          ]"
          :aria-current="isCurrent(step) ? 'step' : undefined"
          :data-testid="`setup-step-${step.key}`"
        >
          <span
            :class="[
              'inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold',
              marker(step),
            ]"
            aria-hidden="true"
          >
            {{ step.done ? '✓' : i + 1 }}
          </span>
          <span class="flex-1">{{ step.label }}</span>
          <span
            v-if="step.done || !step.required"
            :class="[
              'text-xs font-bold uppercase tracking-wide',
              step.done ? 'text-success' : 'text-fg-muted',
            ]"
            >{{ step.done ? 'Done' : 'Optional' }}</span
          >
        </li>
      </ol>

      <!-- ===== Current step detail ===== -->

      <!-- Install (iOS only). No button can do this: iOS exposes no install
             API to web pages, so the whole job here is pointing accurately at
             the browser's own control. -->
      <section
        v-if="currentStep === 'install'"
        data-testid="setup-detail-install"
      >
        <h3 class="mb-1.5 text-base font-extrabold">
          Add Missing Table to your home screen
        </h3>
        <p class="mb-3.5 text-sm text-fg-muted">
          iPhones only allow notifications from apps on your home screen — a
          Safari tab can’t receive them. This takes about 15 seconds and is a
          one-time thing.
        </p>
        <ol
          v-if="install"
          class="mb-3.5 ml-5 list-decimal space-y-3 text-sm [&_span]:text-fg-muted [&_strong]:block"
        >
          <li
            v-for="(s, i) in install.steps"
            :key="i"
            :class="
              s.emphasis &&
              '-ml-2 rounded-r-lg border-l-4 border-accent-400 bg-accent-400/10 px-3 py-2'
            "
            :data-testid="s.emphasis ? 'setup-emphasis' : undefined"
          >
            <strong>{{ s.title }}</strong>
            <span>{{ s.detail }}</span>
          </li>
        </ol>
        <p class="text-[13px] text-fg-muted">
          Instructions for <strong>{{ install?.browserLabel }}</strong>. Once
          it’s installed, open Missing Table from the home-screen icon and come
          back here to finish.
        </p>
      </section>

      <!-- Enable -->
      <section
        v-else-if="currentStep === 'enable'"
        data-testid="setup-detail-enable"
      >
        <h3 class="mb-1.5 text-base font-extrabold">Turn on notifications</h3>
        <p class="mb-3.5 text-sm text-fg-muted">
          Your phone will ask for permission. Tap <strong>Allow</strong> —
          that’s what lets us send you goals and full-time scores.
        </p>
        <AppButton
          variant="primary"
          class="w-full"
          :disabled="loading"
          data-testid="setup-enable-button"
          @click="onEnable"
        >
          {{ loading ? 'Turning on…' : 'Turn on notifications' }}
        </AppButton>
        <AppNotice v-if="lastError" class="mt-2.5">{{ lastError }}</AppNotice>
      </section>

      <!-- Permission denied -->
      <section
        v-else-if="currentStep === 'blocked'"
        data-testid="setup-detail-blocked"
      >
        <h3 class="mb-1.5 text-base font-extrabold">
          Notifications are blocked
        </h3>
        <p class="mb-3.5 text-sm text-fg-muted">
          Your phone is set to block notifications from Missing Table, so we
          can’t ask again from here — it has to be changed in Settings.
        </p>
        <ol
          class="mb-3.5 ml-5 list-decimal space-y-3 text-sm [&_span]:text-fg-muted [&_strong]:block"
        >
          <li>
            <strong>Open Settings on your iPhone</strong>
            <span>Then scroll down to Missing Table.</span>
          </li>
          <li>
            <strong>Tap Notifications</strong>
            <span>Switch "Allow Notifications" on, then come back here.</span>
          </li>
        </ol>
      </section>

      <!-- Follow -->
      <section
        v-else-if="currentStep === 'follow'"
        data-testid="setup-detail-follow"
      >
        <h3 class="mb-1.5 text-base font-extrabold">Follow a team</h3>
        <p class="mb-3.5 text-sm text-fg-muted">
          Notifications are on for this device. The last step is choosing who to
          hear about — we only send alerts for teams you follow.
        </p>
        <p class="text-[13px] text-fg-muted">
          Open a team’s page and tap <strong>Follow</strong>. You can follow as
          many as you like, and change what you get notified about in your
          profile.
        </p>
      </section>

      <!-- Done -->
      <section
        v-else-if="currentStep === 'done'"
        data-testid="setup-detail-done"
      >
        <h3 class="mb-1.5 text-base font-extrabold">You’re all set</h3>
        <p class="mb-3.5 text-sm text-fg-muted">
          You’ll get a push when a team you follow kicks off, scores, reaches
          halftime, or finishes. Send yourself a test from your profile if you’d
          like to see one now.
        </p>
      </section>

      <!-- Push genuinely unavailable. Deliberately NOT shown for an iOS tab:
             iOS hides PushManager outside standalone mode, which reads as
             "unsupported" when the honest answer is "install it first". -->
      <section v-else data-testid="setup-detail-unsupported">
        <h3 class="mb-1.5 text-base font-extrabold">
          This browser can’t do notifications
        </h3>
        <p class="mb-3.5 text-sm text-fg-muted">
          Try Chrome, Edge, Firefox, or Safari 16.4 and later. On iPhone, you’ll
          also need Missing Table on your home screen.
        </p>
      </section>

      <!-- Native install offer. Chromium hands us a real one-tap prompt, so
             outside iOS there is nothing to teach — just a button. Shown
             alongside whatever step the user is on, never as a gate: push
             already works in a tab here (SB-813). -->
      <section
        v-if="canInstall"
        class="mt-4 flex items-center gap-3 rounded-xl border border-line p-3"
        data-testid="setup-native-install"
      >
        <div class="min-w-0 flex-1 text-[13px]">
          <strong class="block">Put it on your home screen</strong>
          <span class="text-fg-muted">
            Optional — notifications work either way. It just saves hunting for
            a tab on match day.
          </span>
        </div>
        <AppButton
          class="shrink-0"
          :disabled="prompting"
          data-testid="setup-native-install-button"
          @click="onInstall"
        >
          {{ prompting ? 'Installing…' : 'Install' }}
        </AppButton>
      </section>

      <div class="mt-4 flex justify-center">
        <AppButton data-testid="setup-dismiss" @click="onClose">
          {{ isComplete ? 'Close' : 'Not now' }}
        </AppButton>
      </div>
    </div>
  </ModalOverlay>
</template>

<script setup>
import { computed, watch } from 'vue';
import AppButton from '../ui/AppButton.vue';
import AppNotice from '../ui/AppNotice.vue';
import ModalOverlay from '../ui/ModalOverlay.vue';
import { useNotificationSetup } from '../../composables/useNotificationSetup';
import { usePushNotifications } from '../../composables/usePushNotifications';
import { getInstallSteps } from '../../utils/pwa';
import { useInstallPrompt } from '../../composables/useInstallPrompt';

const {
  guideOpen,
  guideReason,
  steps,
  currentStep,
  isComplete,
  canInstall,
  close,
  dismissPrompt,
  ensureFollowsLoaded,
} = useNotificationSetup();

const { prompting, promptInstall } = useInstallPrompt();

const { enable, loading, lastError, listSubscriptions } =
  usePushNotifications();

const isCurrent = step => !step.done && step.key === currentStep.value;
const marker = step => {
  if (step.done) return 'bg-pitch text-white';
  if (isCurrent(step)) return 'bg-brand-500 text-white';
  if (!step.required) return 'border border-dashed border-line text-fg-muted';
  return 'bg-line text-fg-muted';
};

// Recomputed on open rather than at import time — a user can install mid-session
// and reopen the guide, and the standalone check has to reflect that.
const install = computed(() => (guideOpen.value ? getInstallSteps() : null));

const heading = computed(() => {
  if (isComplete.value) return 'Notifications are on';
  if (guideReason.value === 'follow') return 'One more step to get alerts';
  return 'Get live match alerts';
});

const subheading = computed(() => {
  if (isComplete.value) {
    return 'Nothing left to do — alerts will arrive on this device.';
  }
  if (guideReason.value === 'follow') {
    return 'Following a team saves it to your list. Getting a push takes a bit more.';
  }
  return 'Goals, kickoff, halftime and full-time — pushed to your phone as they happen.';
});

async function onEnable() {
  const result = await enable();
  if (result.success) {
    // Re-read the authoritative backend state rather than trusting the local
    // flag, so the checklist can't tick a step the server didn't record (SB-52).
    await listSubscriptions();
  }
}

async function onInstall() {
  await promptInstall();
}

function onClose() {
  // Closing an unfinished guide is a "leave me alone" signal — record it so
  // the unprompted first-login version doesn't reappear on the next visit.
  if (isComplete.value) close();
  else dismissPrompt();
}

watch(guideOpen, open => {
  if (!open) return;
  ensureFollowsLoaded();
  // The push subscription list is the only trustworthy source for whether
  // "enable" is really done; permission alone lies (SB-52).
  listSubscriptions();
});
</script>
