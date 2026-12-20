import { ref, watch } from 'vue';
import { useDeliveryPoll } from '@/composables/useDeliveryPoll';
import { ask, tell } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { resendConfirmText, resendLabel } from '@/utils/inviteResend';

/**
 * The invitations this person has sent, and what can be done to one. `busyId`
 * is the invite being resent or retried.
 */
export function useInvites() {
  const authStore = useAuthStore();
  const invites = ref([]);
  const status = ref('');
  const loading = ref(true);
  const error = ref('');
  const busyId = ref(null);

  const request = (path, options) =>
    authStore.apiRequest(`${getApiBaseUrl()}/api/invites${path}`, options);

  const fetchInvites = async () => {
    const query = status.value ? `?status=${status.value}` : '';
    invites.value = (await request(`/my-invites${query}`)) || [];
    poll.afterLoad(invites.value);
  };

  // "Sending…" becomes Delivered by webhook a moment later: fetch again
  // quietly until it does, for up to a minute (SB-2113).
  const poll = useDeliveryPoll(() =>
    fetchInvites().catch(err => console.error('Invite refresh failed:', err))
  );

  const load = async () => {
    error.value = '';
    try {
      await fetchInvites();
    } catch (err) {
      error.value = err.message || 'Failed to load invites';
    } finally {
      loading.value = false;
    }
  };
  watch(status, load);

  /** After a new send: the email gets its own minute to report in. */
  const reload = () => {
    poll.restart();
    return load();
  };

  /** Resolves to whether it was cancelled. */
  const cancel = async invite => {
    const sure = await ask({
      title: 'Cancel invite?',
      message: 'Are you sure you want to cancel this invite?',
      confirmText: 'Cancel invite',
      cancelText: 'Keep it',
      danger: true,
    });
    if (!sure) return false;
    try {
      await request(`/${invite.id}`, { method: 'DELETE' });
    } catch (err) {
      console.error('Error cancelling invite:', err);
      tell('Failed to cancel invite. Please try again.', 'danger');
      return false;
    }
    await load();
    return true;
  };

  // An expired or cancelled invite is reopened for 30 days first, so its code
  // works again (SB-1962).
  const resend = async invite => {
    const label = resendLabel(invite);
    const sure = await ask({
      title: `${label}?`,
      message: resendConfirmText(invite),
      confirmText: label,
    });
    if (!sure) return;
    busyId.value = invite.id;
    try {
      await request(`/admin/${invite.id}/resend-email`, { method: 'POST' });
      tell(`Sent the invite to ${invite.email}.`);
      await reload();
    } catch (err) {
      tell(`Failed to resend: ${err.message}`, 'danger');
    } finally {
      busyId.value = null;
    }
  };

  const retryTestflight = async invite => {
    busyId.value = invite.id;
    try {
      const data = await request(`/admin/${invite.id}/testflight/retry`, {
        method: 'POST',
      });
      if (data?.testflight_status === 'failed') {
        tell(
          `TestFlight still failing: ${data.testflight_error || 'unknown'}`,
          'danger'
        );
      }
      await load();
    } catch (err) {
      tell(`Failed to retry TestFlight: ${err.message}`, 'danger');
    } finally {
      busyId.value = null;
    }
  };

  return {
    invites,
    status,
    loading,
    error,
    busyId,
    load,
    reload,
    cancel,
    resend,
    retryTestflight,
  };
}
