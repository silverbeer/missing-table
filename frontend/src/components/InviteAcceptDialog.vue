<template>
  <!-- A signed-in user opened an invite link (?code=). Signup never touches an
       existing account (SB-1864), so the invite is accepted here, on the
       user's own account, after they confirm. -->
  <ConfirmModal
    :show="status === 'confirm' || status === 'accepting' || status === 'error'"
    :title="title"
    :confirm-text="status === 'error' ? 'Try again' : 'Join'"
    cancel-text="Not now"
    loading-text="Joining..."
    :loading="status === 'accepting'"
    @confirm="accept"
    @cancel="$emit('done')"
  >
    <p
      v-if="status === 'error'"
      class="text-sm text-red-600 dark:text-red-400"
      data-testid="invite-accept-error"
    >
      {{ ACCEPT_FAILED }}
    </p>
  </ConfirmModal>
  <ConfirmModal
    :show="status === 'invalid'"
    title="This invite can't be used"
    :message="INVALID"
    confirm-text="OK"
    cancel-text="Close"
    @confirm="$emit('done')"
    @cancel="$emit('done')"
  />
</template>

<script>
import { computed, onMounted, ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import ConfirmModal from '@/components/ConfirmModal.vue';

// Generic on purpose: the reason an invite fails (used, expired, addressed to
// someone else) is not shown.
const INVALID = 'This invite link has expired or has already been used.';
const ACCEPT_FAILED =
  "This invite couldn't be accepted. Ask whoever sent it for a new one.";

const ROLE_LABELS = {
  club_manager: 'a manager',
  club_fan: 'a fan',
  team_manager: 'a manager',
  team_player: 'a player',
  team_fan: 'a fan',
};

export default {
  name: 'InviteAcceptDialog',
  components: { ConfirmModal },
  props: {
    code: { type: String, required: true },
  },
  emits: ['done'],
  setup(props, { emit }) {
    const authStore = useAuthStore();
    // validating -> confirm -> accepting -> (done) | error; or invalid
    const status = ref('validating');
    const invite = ref(null);

    const title = computed(() => {
      const inv = invite.value;
      if (!inv) return '';
      const where = inv.team_name || inv.club_name || 'the team';
      const role = ROLE_LABELS[inv.invite_type] || 'a member';
      return `Join ${where} as ${role}?`;
    });

    onMounted(async () => {
      try {
        const response = await fetch(
          `${getApiBaseUrl()}/api/invites/validate/${encodeURIComponent(props.code)}`
        );
        const data = response.ok ? await response.json() : null;
        if (!data || data.claimable === false) {
          status.value = 'invalid';
          return;
        }
        invite.value = data;
        status.value = 'confirm';
      } catch {
        status.value = 'invalid';
      }
    });

    const accept = async () => {
      status.value = 'accepting';
      const result = await authStore.acceptInvite(props.code);
      if (result.success) {
        emit('done', result.data);
      } else {
        status.value = 'error';
      }
    };

    return { status, title, accept, INVALID, ACCEPT_FAILED };
  },
};
</script>
