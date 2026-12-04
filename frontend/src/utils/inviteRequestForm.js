/**
 * The public invite request form (SB-2001): who is asking.
 *
 * A player names one team exactly — age group, HG/AD and jersey number are
 * required, because a team_player invite needs all three. A fan may follow
 * one team (age group + level → team_fan) or a whole club (neither →
 * club_fan), so both are optional. Mirrors
 * backend/services/invite_request_profile.py.
 *
 * Public page: the copy says HG / AD, never the league's own words.
 */

// Fixed list: the form is logged-out and cannot read age groups. The server
// resolves the name and refuses one it does not know.
export const REQUEST_AGE_GROUPS = ['U13', 'U14', 'U15', 'U16', 'U17', 'U19'];

export const REQUEST_ROLES = [
  { value: 'player', label: 'Player' },
  { value: 'fan', label: 'Fan' },
];

export const REQUEST_LEVELS = [
  { value: 'hg', label: 'HG' },
  { value: 'ad', label: 'AD' },
];

export const emptyInviteRequest = () => ({
  email: '',
  name: '',
  team: '',
  requester_role: '',
  age_group: '',
  team_level: '',
  jersey_number: '',
  reason: '',
  wants_ios_beta: false,
  wants_android: false,
  website: '', // Honeypot: hidden from people, bots fill it.
});

const jerseyValue = raw => {
  if (raw === '' || raw == null) return null;
  const n = Number(raw);
  return Number.isInteger(n) ? n : NaN;
};

/** The first thing to fix before submitting, in words, or null. */
export const inviteRequestError = form => {
  if (!form.team?.trim()) return 'Enter your team or club.';
  if (!REQUEST_ROLES.some(r => r.value === form.requester_role)) {
    return 'Choose player or fan.';
  }
  if (form.requester_role !== 'player') return null;
  if (!form.age_group) return 'Players: choose an age group.';
  if (!form.team_level) return 'Players: choose HG or AD.';
  const number = jerseyValue(form.jersey_number);
  if (number === null) return 'Players: enter a jersey number.';
  if (Number.isNaN(number) || number < 0 || number > 99) {
    return 'Jersey number must be 0 to 99.';
  }
  return null;
};

/** The body to POST. A fan sends no jersey number; blanks go as null. */
export const inviteRequestPayload = form => {
  const player = form.requester_role === 'player';
  return {
    email: form.email,
    name: form.name,
    team: form.team.trim(),
    reason: form.reason || null,
    wants_ios_beta: Boolean(form.wants_ios_beta),
    wants_android: Boolean(form.wants_android),
    website: form.website,
    requester_role: form.requester_role,
    age_group: form.age_group || null,
    team_level: form.team_level || null,
    jersey_number: player ? jerseyValue(form.jersey_number) : null,
  };
};
