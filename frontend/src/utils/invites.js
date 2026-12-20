/** Invitations: what they are called and what is sent. Pure: no API, no Vue. */

const TYPE_LABELS = {
  club_manager: 'Club Manager',
  club_fan: 'Club Fan',
  team_manager: 'Team Manager',
  team_player: 'Team Player',
  team_fan: 'Team Fan',
};

export const inviteTypeLabel = type => TYPE_LABELS[type] || type;

/**
 * The invite types a role may create, as the server allows them (SB-2273):
 * an admin any, a club manager only fans of their own club. Offering more
 * only produced an invite the server refused.
 */
const TYPES_BY_ROLE = {
  admin: [
    'club_manager',
    'club_fan',
    'team_manager',
    'team_player',
    'team_fan',
  ],
  club_manager: ['club_fan'],
};

export const inviteTypesFor = role =>
  (TYPES_BY_ROLE[role] || []).map(value => ({
    value,
    label: TYPE_LABELS[value],
  }));

/** Club invites name a club; every other type names a team and an age group. */
export const isClubInvite = type =>
  type === 'club_manager' || type === 'club_fan';

export const emptyInviteForm = () => ({
  inviteType: '',
  clubId: '',
  teamId: '',
  ageGroupId: '',
  email: '',
  jerseyNumber: null,
  seasonId: null,
  note: '',
  iosBeta: false,
  testflightEmail: '',
  androidUser: false,
});

/**
 * Where a filled-in form goes and what it sends. The app flags (SB-1314,
 * SB-1957) and the link to an invite request (SB-1312) are for admins only:
 * the managers' endpoints refuse them.
 */
export const inviteRequest = (form, { role, requestId = null }) => {
  const isAdmin = role === 'admin';
  const body = { email: form.email || null, note: form.note || null };

  if (isAdmin && form.iosBeta) {
    body.ios_beta = true;
    body.testflight_email = form.testflightEmail || form.email || null;
  }
  if (isAdmin && form.androidUser) body.android_user = true;
  if (isAdmin && requestId) body.invite_request_id = requestId;

  if (isClubInvite(form.inviteType)) {
    body.club_id = parseInt(form.clubId);
    const byClubManager =
      role === 'club_manager' && form.inviteType === 'club_fan';
    return {
      path: byClubManager
        ? '/club-manager/club-fan'
        : `/admin/${form.inviteType.replace('_', '-')}`,
      body,
    };
  }

  body.invite_type = form.inviteType;
  body.team_id = parseInt(form.teamId);
  body.age_group_id = parseInt(form.ageGroupId);
  if (form.inviteType === 'team_player') {
    if (form.jerseyNumber) body.jersey_number = form.jerseyNumber;
    if (form.seasonId) body.season_id = form.seasonId;
  }
  return { path: `/admin/${form.inviteType.replace('_', '-')}`, body };
};

/** Who an invite is for: a club, or a team at one age group. */
export const invitedTo = invite => {
  if (invite.club_id) return invite.clubs?.name || `Club ${invite.club_id}`;
  return (
    [invite.teams?.name, invite.age_groups?.name].filter(Boolean).join(' - ') ||
    '—'
  );
};

export const redeemedBy = invite =>
  invite.used_by_user
    ? invite.used_by_user.display_name || invite.used_by_user.username
    : null;

export const registrationLink = (code, origin) =>
  `${origin}/register?code=${code}`;

/** The message to paste into a chat or an email. */
export const inviteMessage = (invite, { origin, orgName = '' }) => {
  const role = inviteTypeLabel(invite.invite_type);
  const expires = new Date(invite.expires_at).toLocaleDateString('en-US', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });
  const number = invite.jersey_number
    ? `\n\n🏃 Your shirt number #${invite.jersey_number} has been reserved for you!`
    : '';

  return `🎉 You're Invited!

You've been invited to join Missing Table as a ${role}${orgName ? ` for ${orgName}` : ''}!${number}

📋 To get started:

1️⃣ Click this link to register:
   ${registrationLink(invite.invite_code, origin)}

2️⃣ Fill out the registration form:
   • Username (required) - choose a unique username
   • Password (required) - create a secure password
   • Invite Code - already filled in for you ✅
   • Display Name (optional)
   • Email (optional)

3️⃣ Click "Sign Up" and you're done!

🔑 You'll automatically have ${role} access once registered.

⏰ This invite expires on ${expires}.

❓ Questions? Reply to this message for help.`;
};

const TESTFLIGHT_TONES = {
  pending: 'warning',
  added: 'success',
  failed: 'danger',
};
export const testflightTone = status => TESTFLIGHT_TONES[status] || 'neutral';

/** An add that has not gone through yet can be tried again (SB-1314). */
export const canRetryTestflight = invite =>
  ['failed', 'pending'].includes(invite.testflight_status);
