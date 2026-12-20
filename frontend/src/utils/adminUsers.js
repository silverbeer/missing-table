/** The Users screen's rules (SB-803, SB-1125). Pure: no API, no Vue. */

// The hyphen convention; the backend accepts both spellings and roles.js
// normalizes. Do not introduce a third form here.
export const ROLE_OPTIONS = [
  'admin',
  'club_manager',
  'club-fan',
  'team-manager',
  'team-player',
  'team-fan',
];

/**
 * The address this account can actually be reached at, or null (SB-1125).
 *
 * MT keeps username as the primary identifier and synthesises
 * `username@missingtable.local` so Supabase Auth has something to key on.
 * That is a login identity, not a mailbox — nothing can be delivered to it,
 * `.local` being reserved for mDNS. Showing it in a column headed Email would
 * tell an admin the account is reachable when it is not, which is worse than
 * showing nothing.
 */
export const contactEmail = user => {
  const email = user?.email;
  if (!email || email.endsWith('@missingtable.local')) return null;
  return email;
};

/**
 * Whether the role implies a `team` or a `club` that the account lacks. Four
 * real accounts were in that state, and looked like any other.
 */
export const lacksAffiliation = (user, kind) => {
  const role = (user.role || '').replace(/_/g, '-');
  if (kind === 'club') return role.startsWith('club-') && !user.club_id;
  return role.startsWith('team-') && role !== 'team-fan' && !user.team_id;
};

/** The editor's starting point. An address nothing can reach opens empty. */
export const userForm = user => ({
  role: user.role,
  team_id: user.team_id ?? null,
  club_id: user.club_id ?? null,
  assigned_age_group_id: user.assigned_age_group_id ?? null,
  email: contactEmail(user) ?? '',
  android_user: Boolean(user.android_user),
});

/**
 * What to PATCH, or null when nothing changed. The age group goes only when it
 * changed: the API clears it on a team change it was not sent with, and the
 * old value would be refused by the new team. An empty email is how the
 * address is cleared, so it too goes only when changed.
 */
export const userChanges = (user, form) => {
  const before = userForm(user);
  const after = { ...form, email: form.email.trim() };
  const changed = Object.keys(before).filter(key => before[key] !== after[key]);
  if (!changed.length) return null;
  for (const key of ['assigned_age_group_id', 'email']) {
    if (!changed.includes(key)) delete after[key];
  }
  return after;
};
