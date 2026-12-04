// Invite request -> invitation (SB-1312).

const INVITE_TYPE_LABELS = {
  club_manager: 'Club Manager',
  club_fan: 'Club Fan',
  team_manager: 'Team Manager',
  team_player: 'Team Player',
  team_fan: 'Team Fan',
};

const LEVEL_LABELS = { hg: 'HG', ad: 'AD' };

/**
 * Who asked, in one line (SB-2001): "Player · U15 HG · #7", "Fan · U16 AD",
 * "Fan". `null` for a request made before the form asked.
 */
export const requesterSummary = request => {
  const role = request?.requester_role;
  if (role !== 'player' && role !== 'fan') return null;
  const team = [request.age_group?.name, LEVEL_LABELS[request.team_level]]
    .filter(Boolean)
    .join(' ');
  const number =
    request.jersey_number != null ? `#${request.jersey_number}` : null;
  return [role === 'player' ? 'Player' : 'Fan', team, number]
    .filter(Boolean)
    .join(' · ');
};

/**
 * The invite a request most likely becomes (SB-2001): a player → team_player;
 * a fan of one age group's team → team_fan; a fan of a whole club → club_fan.
 * `''` when the request never said, so the admin picks.
 */
export const suggestedInviteType = request => {
  if (request?.requester_role === 'player') return 'team_player';
  if (request?.requester_role === 'fan') {
    return request.age_group_id != null ? 'team_fan' : 'club_fan';
  }
  return '';
};

/**
 * What AdminInvites needs to open its form pre-filled from a request.
 * The invite form has no name field, so the name goes in the note. The
 * requester's answers (SB-2001) suggest the invite type, age group and
 * jersey number; the club/team is still the admin's to match from the
 * free-text Team/Club.
 */
export const invitePrefillFromRequest = request => {
  const inviteType = suggestedInviteType(request);
  const form = {
    email: request.email || '',
    note: request.name || '',
    iosBeta: Boolean(request.wants_ios_beta),
    androidUser: Boolean(request.wants_android),
  };
  if (inviteType) form.inviteType = inviteType;
  if (request.age_group_id != null) {
    form.ageGroupId = String(request.age_group_id);
  }
  if (inviteType === 'team_player' && request.jersey_number != null) {
    form.jerseyNumber = request.jersey_number;
  }
  return {
    request: { id: request.id, name: request.name, email: request.email },
    form,
  };
};

/** One-line summary of the invitation linked to a request. */
export const linkedInviteSummary = invitation =>
  [
    invitation.invite_code,
    INVITE_TYPE_LABELS[invitation.invite_type] || invitation.invite_type,
    invitation.status,
  ].join(' · ');
