/**
 * Resending an invitation from the admin (SB-1962).
 *
 * The backend decides what a resend does (`resend_update` in
 * invite_service.py): a pending invite is emailed as it is; an expired or
 * cancelled one is reopened for 30 days first, so its code works again; a used
 * one cannot be resent. These helpers mirror that for the buttons and the
 * confirm text, so the admin knows which of the two is about to happen.
 */

export const REOPENABLE_STATUSES = ['expired', 'cancelled'];

/** Whether the Resend button belongs on this invite. */
export function canResendInvite(invite) {
  if (!invite?.email) return false;
  return (
    invite.status === 'pending' || REOPENABLE_STATUSES.includes(invite.status)
  );
}

/** The button's label: "Resend", or "Reopen & resend" for a dead code. */
export function resendLabel(invite) {
  return REOPENABLE_STATUSES.includes(invite?.status)
    ? 'Reopen & resend'
    : 'Resend';
}

/** The confirm question, which says what will change. */
export function resendConfirmText(invite) {
  if (REOPENABLE_STATUSES.includes(invite?.status)) {
    return `Reopen this ${invite.status} invite for 30 days and email it to ${invite.email}?`;
  }
  return `Resend the invite email to ${invite?.email}?`;
}

/** Badge colours per status; cancelled is grey so it never reads as a timeout. */
export function inviteStatusClass(status) {
  return (
    {
      pending: 'bg-yellow-100 text-yellow-800',
      used: 'bg-green-100 text-green-800',
      expired: 'bg-red-100 text-red-800',
      cancelled: 'bg-gray-200 text-gray-700',
    }[status] || 'bg-gray-100 text-gray-700'
  );
}
