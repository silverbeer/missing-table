<template>
  <AuthPanel
    :tagline="
      showInviteSignup ? 'Create your account' : 'Sign in to your account'
    "
  >
    <form class="space-y-4" @submit.prevent="handleSubmit">
      <AppField label="Username:" for="username">
        <AppInput
          id="username"
          ref="usernameInput"
          v-model="form.username"
          type="text"
          required
          :disabled="authStore.state.loading"
          placeholder="Enter your username"
          pattern="[a-zA-Z0-9_]{3,50}"
          title="Username must be 3-50 characters (letters, numbers, underscores only)"
          data-testid="username-input"
        />
      </AppField>

      <!--
        The rule, stated before submit and counted while typing (SB-1123,
        SB-2080). Login stays lenient on purpose — an account with an
        older, shorter password still has to be able to sign in.
      -->
      <AppField label="Password:" for="password">
        <PasswordInput
          id="password"
          v-model="form.password"
          :disabled="authStore.state.loading"
          :placeholder="
            isSignup
              ? `At least ${MIN_PASSWORD_LENGTH} characters`
              : 'Enter your password'
          "
          :autocomplete="isSignup ? 'new-password' : 'current-password'"
          :show-policy="isSignup"
        />
      </AppField>

      <template v-if="showInviteSignup">
        <AppField label="Invite Code:" for="inviteCode">
          <AppInput
            id="inviteCode"
            v-model="form.inviteCode"
            type="text"
            required
            :disabled="authStore.state.loading"
            placeholder="Enter your invite code"
            @blur="validateInviteCode"
          />
          <AppNotice v-if="inviteInfo" tone="success" class="mt-2 font-medium">
            {{ formatInviteMessage(inviteInfo) }}
          </AppNotice>
        </AppField>

        <AppField label="Display Name (optional):" for="displayName">
          <AppInput
            id="displayName"
            v-model="form.displayName"
            type="text"
            :disabled="authStore.state.loading"
            placeholder="Enter your display name"
          />
        </AppField>

        <AppField label="Email:" for="email">
          <AppInput
            id="email"
            v-model="form.email"
            type="email"
            required
            :disabled="authStore.state.loading"
            placeholder="Enter your email (for password recovery)"
          />
        </AppField>
      </template>

      <AppNotice v-if="authStore.state.error" data-testid="error-message">
        <span>{{ authStore.state.error }}</span>
        <p v-if="showInviteSignup" class="mt-2 text-xs">
          Stuck? Email
          <SupportEmailLink
            :subject="supportSubjectForError"
            :body="supportBodyForError"
          />
          and we'll help.
        </p>
      </AppNotice>

      <AppButton
        type="submit"
        variant="primary"
        class="w-full"
        :disabled="authStore.state.loading"
        data-testid="login-button"
      >
        {{
          authStore.state.loading
            ? 'Processing...'
            : isSignup
              ? 'Sign Up'
              : 'Login'
        }}
      </AppButton>
    </form>

    <GoogleButton
      v-if="!showInviteSignup"
      lead="or continue with"
      :disabled="authStore.state.loading"
      data-testid="google-login-button"
      @click="handleGoogleLogin"
    >
      Continue with Google
    </GoogleButton>
    <!-- Signing up with Google needs a valid invite code first. -->
    <GoogleButton
      v-else-if="inviteInfo"
      lead="or sign up with"
      :disabled="authStore.state.loading"
      data-testid="google-signup-button"
      @click="handleGoogleSignUp"
    >
      Sign up with Google
    </GoogleButton>

    <template #footer>
      <div data-testid="form-footer">
        <template v-if="!showInviteSignup">
          <p>
            Have an invite code?
            <AppButton
              variant="quiet"
              data-testid="signup-link"
              @click="showInviteForm"
            >
              Click here to Sign Up
            </AppButton>
          </p>
          <p>
            <AppButton
              variant="quiet"
              data-testid="forgot-password-link"
              @click="$emit('show-forgot-password')"
            >
              Forgot password?
            </AppButton>
          </p>
        </template>
        <template v-else>
          <p>
            Already have an account?
            <AppButton
              variant="quiet"
              data-testid="login-link"
              @click="showLoginForm"
            >
              Login
            </AppButton>
          </p>
          <p class="mt-2" data-testid="invite-support-line">
            Need help with your invite? Contact
            <SupportEmailLink
              :subject="supportSubjectForInvite"
              :body="supportBodyForInvite"
            />.
          </p>
        </template>
      </div>
    </template>
  </AuthPanel>
</template>

<script>
import { ref, reactive, computed, onMounted, nextTick } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { MIN_PASSWORD_LENGTH, passwordProblem } from '@/constants/password';
import { getApiBaseUrl } from '../config/api';
import SupportEmailLink from '@/components/SupportEmailLink.vue';
import PasswordInput from '@/components/PasswordInput.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AuthPanel from '@/components/auth/AuthPanel.vue';
import GoogleButton from '@/components/auth/GoogleButton.vue';

export default {
  name: 'LoginForm',
  components: {
    AppButton,
    AppField,
    AppInput,
    AppNotice,
    AuthPanel,
    GoogleButton,
    PasswordInput,
    SupportEmailLink,
  },
  emits: ['login-success', 'show-forgot-password'],
  setup(props, { emit }) {
    const authStore = useAuthStore();
    const isSignup = ref(false);
    const showInviteSignup = ref(false);
    const inviteInfo = ref(null);
    const usernameInput = ref(null);

    const form = reactive({
      username: '',
      password: '',
      displayName: '',
      email: '', // Optional email for invite signups
      inviteCode: '',
    });

    const showInviteForm = () => {
      showInviteSignup.value = true;
      isSignup.value = true;
      authStore.clearError();
    };

    const showLoginForm = () => {
      showInviteSignup.value = false;
      isSignup.value = false;
      authStore.clearError();
    };

    const validateInviteCode = async () => {
      if (!form.inviteCode || form.inviteCode.length < 8) {
        inviteInfo.value = null;
        return;
      }

      try {
        const response = await fetch(
          `${getApiBaseUrl()}/api/invites/validate/${form.inviteCode}`
        );

        if (response.ok) {
          const data = await response.json();
          inviteInfo.value = data;
          // Roster-claim preflight (SB-287): the invite is real but its
          // roster spot can't be claimed - block before the user fills
          // out the form.
          if (data.claimable === false) {
            authStore.setError(
              data.claim_reason || 'This invite can no longer be used.'
            );
          }
        } else {
          inviteInfo.value = null;
          authStore.setError('Invalid or expired invite code');
        }
      } catch (error) {
        console.error('Error validating invite:', error);
        inviteInfo.value = null;
      }
    };

    const formatInviteMessage = invite => {
      // Format user-friendly invite message without exposing internal role names
      const inviteType = invite.invite_type;
      const teamName = invite.team_name;
      const clubName = invite.club_name;

      const typeLabels = {
        club_manager: { label: 'Manager', entity: clubName },
        club_fan: { label: 'Fan', entity: clubName },
        team_manager: { label: 'Manager', entity: teamName },
        team_player: { label: 'Player', entity: teamName },
        team_fan: { label: 'Fan', entity: teamName },
      };

      const config = typeLabels[inviteType] || {
        label: '',
        entity: teamName || clubName,
      };
      return `✓ Valid ${config.label} invite for ${config.entity}`;
    };

    const handleGoogleLogin = async () => {
      authStore.clearError();
      // No invite code for login - just redirect to Google
      const result = await authStore.signInWithGoogle(null, null);
      if (!result.success) {
        console.error('Google login failed:', result.error);
      }
      // User will be redirected to Google, then back to /auth/callback
    };

    const handleGoogleSignUp = async () => {
      authStore.clearError();
      // Pass the invite code and display name through localStorage
      const result = await authStore.signInWithGoogle(
        form.inviteCode,
        form.displayName || null
      );
      if (!result.success) {
        console.error('Google sign-up failed:', result.error);
      }
      // User will be redirected to Google, then back to /auth/callback
    };

    const handleSubmit = async () => {
      authStore.clearError();

      // Catch the commonest rejection here rather than after a round trip.
      // The server still decides — it also blocks common words and passwords
      // containing the username, which this cannot see.
      if (isSignup.value) {
        const problem = passwordProblem(form.password);
        if (problem) {
          authStore.setError(problem);
          return;
        }
      }

      if (isSignup.value && showInviteSignup.value) {
        const result = await authStore.signupWithInvite(
          form.username,
          form.password,
          form.displayName,
          form.inviteCode,
          form.email // Optional email
        );
        if (result.success) {
          // Role and team are already set by the backend via invite code
          // Now log the user in automatically
          const loginResult = await authStore.login(
            form.username,
            form.password
          );
          if (loginResult.success) {
            emit('login-success');
          }
        } else if (result.error === 'Username is already taken') {
          // Signup never changes an existing account (SB-1864). A role or
          // team change for an existing account goes through an admin.
          authStore.setError(
            'Username is already taken. Already have an account? Sign in instead — to change your role or team, ask a club admin or MT admin.'
          );
        }
      } else {
        const result = await authStore.login(form.username, form.password);
        if (result.success) {
          emit('login-success');
        }
      }
    };

    onMounted(() => {
      // Check for invite code in URL query parameter
      const urlParams = new URLSearchParams(window.location.search);
      const inviteCode = urlParams.get('code');

      if (inviteCode) {
        // Switch to invite signup form and pre-fill the code
        showInviteSignup.value = true;
        isSignup.value = true;
        form.inviteCode = inviteCode;

        // Validate the invite code automatically
        validateInviteCode();
      } else {
        nextTick(() => usernameInput.value?.focus());
      }
    });

    const supportSubjectForInvite = computed(() =>
      form.inviteCode
        ? `Help with invite code ${form.inviteCode}`
        : 'Help with my Missing Table invite'
    );
    const supportBodyForInvite = computed(() => {
      const lines = ['Hi support team,', '', 'I need help with my invite.'];
      if (form.inviteCode) lines.push('', `Invite code: ${form.inviteCode}`);
      if (form.email) lines.push(`Email on invite: ${form.email}`);
      return lines.join('\n');
    });
    const supportSubjectForError = computed(
      () => supportSubjectForInvite.value
    );
    const supportBodyForError = computed(() => {
      const lines = ['Hi support team,', '', 'I hit an error during signup:'];
      if (authStore.state.error) lines.push('', authStore.state.error);
      if (form.inviteCode) lines.push('', `Invite code: ${form.inviteCode}`);
      if (form.email) lines.push(`Email on invite: ${form.email}`);
      return lines.join('\n');
    });

    return {
      authStore,
      MIN_PASSWORD_LENGTH,
      isSignup,
      showInviteSignup,
      form,
      usernameInput,
      inviteInfo,
      showInviteForm,
      showLoginForm,
      validateInviteCode,
      formatInviteMessage,
      handleSubmit,
      handleGoogleLogin,
      handleGoogleSignUp,
      supportSubjectForInvite,
      supportBodyForInvite,
      supportSubjectForError,
      supportBodyForError,
    };
  },
};
</script>
