// Rules for one match in a play-off bracket (SB-2246), as the bracket API
// returns it. `user` is what the rules need to know about who is looking:
// { isAdmin, isTeamManager, isClubManager, teamId, clubId }, or null.

const decided = slot =>
  slot.match_status === 'completed' || slot.match_status === 'forfeit';

const hasScore = slot => slot.home_score != null && slot.away_score != null;

export const isWinner = (slot, side) => {
  if (!decided(slot) || !hasScore(slot)) return false;
  return side === 'home'
    ? slot.home_score > slot.away_score
    : slot.away_score > slot.home_score;
};

/** A forfeit is recorded 3-0: the side on 0 is the one that forfeited. */
export const isForfeitTeam = (slot, side) => {
  if (slot.match_status !== 'forfeit') return false;
  return side === 'home'
    ? slot.home_score === 0 && slot.away_score === 3
    : slot.away_score === 0 && slot.home_score === 3;
};

export const canManageSlot = (slot, user) => {
  if (!user) return false;
  if (user.isAdmin) return true;
  if (user.isTeamManager && user.teamId) {
    return (
      slot.home_team_id === user.teamId || slot.away_team_id === user.teamId
    );
  }
  if (user.isClubManager && user.clubId) {
    return (
      slot.home_club_id === user.clubId || slot.away_club_id === user.clubId
    );
  }
  return false;
};

/** A manager can send only their own winner through. A draw is for an admin. */
export const canAdvanceSlot = (slot, user) => {
  if (!canManageSlot(slot, user) || !decided(slot) || !hasScore(slot)) {
    return false;
  }
  if (slot.round === 'final' || slot.home_score === slot.away_score) {
    return false;
  }
  if (user.isAdmin) return true;
  const side = slot.home_score > slot.away_score ? 'home' : 'away';
  if (user.isTeamManager) return slot[`${side}_team_id`] === user.teamId;
  if (user.isClubManager) return slot[`${side}_club_id`] === user.clubId;
  return false;
};

export const canForfeitSlot = (slot, user) =>
  canManageSlot(slot, user) &&
  ['scheduled', 'live'].includes(slot.match_status) &&
  Boolean(slot.home_team_id && slot.away_team_id);

const asDate = iso => {
  const date = iso ? new Date(iso) : null;
  return date && !isNaN(date.getTime()) ? date : null;
};

/** "2026-06-13" -> "Jun 13", on the day it names in any time zone. */
export const slotDate = day =>
  day
    ? new Date(`${day}T00:00:00`).toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
      })
    : '';

export const slotTime = iso =>
  asDate(iso)?.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
  }) ?? '';

/** Local "HH:MM" for a time input. */
export const timeInputValue = iso => {
  const date = asDate(iso);
  if (!date) return '';
  const two = n => String(n).padStart(2, '0');
  return `${two(date.getHours())}:${two(date.getMinutes())}`;
};
