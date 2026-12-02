/**
 * Profile → App access (SB-1957): what each platform's row says, from
 * `GET /api/app-access/me` — `{ android: {has_access, request}, ios: {...} }`.
 * Pure, so every state is tested without mounting the card.
 *
 * States:
 *   has       — Android: the install link. iPhone: in TestFlight.
 *   pending   — asked, waiting for an admin.
 *   approving — iPhone approved but TestFlight has not taken it yet.
 *   declined  — an admin said no this time; they may ask again.
 *   none      — never asked (the default for everyone).
 */

export const PLATFORM_LABELS = {
  android: 'Android app',
  ios: 'iPhone beta',
};

const shortDate = iso => {
  const d = new Date(iso || '');
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
};

/** `{ state, text, canRequest }` for one platform. Absent summary = 'none'. */
export function appAccessRow(summary, platform) {
  const entry = summary?.[platform] || { has_access: false, request: null };
  const req = entry.request;
  if (entry.has_access) {
    return {
      state: 'has',
      text:
        platform === 'android'
          ? 'You have the Android app.'
          : "You're in the iPhone beta. Apple emails a TestFlight invitation to install it.",
      canRequest: false,
    };
  }
  if (req?.status === 'pending') {
    const when = shortDate(req.created_at);
    return {
      state: 'pending',
      text: `Requested${when ? ` ${when}` : ''}. Waiting for an admin to approve it.`,
      canRequest: false,
    };
  }
  if (req?.status === 'approved') {
    // Only the iPhone gets here: approved, but TestFlight has not added them.
    return {
      state: 'approving',
      text: "Approved. We're adding you to TestFlight; Apple will email you.",
      canRequest: false,
    };
  }
  if (req?.status === 'declined') {
    return {
      state: 'declined',
      text: 'Not approved this time. You can ask again.',
      canRequest: true,
    };
  }
  return { state: 'none', text: '', canRequest: true };
}
