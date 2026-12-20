/**
 * The match page's hero (SB-1906): when a match kicks off, said the way the
 * tournament schedule says it.
 *
 * A tournament's schedule lists kickoffs in venue time (SB-1883), so the
 * match page leads with venue time too, and adds the viewer's own clock only
 * when it reads differently. Before this the list said 3:15 PM and the page
 * said 5:15 PM for the same match.
 */

import {
  formatKickoff,
  venueTimeZone,
  zoneAbbreviation,
} from './tournamentDays';
import { roundLabel } from './tournamentRounds';

const viewerZone = () => {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || null;
  } catch {
    return null;
  }
};

/**
 * `{ clock, zone, yourTime }` for a match's kickoff, or null without one.
 *
 * `clock` is venue time for a tournament match whose venue has a known zone,
 * the viewer's time otherwise. `zone` ("MST") is set only when the clock is
 * venue time and that is not the viewer's zone. `yourTime` is the viewer's
 * clock when it reads differently from `clock`, else null.
 */
export function heroKickoff(match, localZone = viewerZone()) {
  const iso = match?.scheduled_kickoff;
  if (!iso) return null;
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return null;

  const venue = match?.tournament_id
    ? venueTimeZone({ location: match.tournament_location })
    : null;
  if (!venue || venue === localZone) {
    return { clock: formatKickoff(iso, localZone), zone: null, yourTime: null };
  }
  const clock = formatKickoff(iso, venue);
  const mine = formatKickoff(iso, localZone);
  return {
    clock,
    zone: zoneAbbreviation(venue, at) || null,
    yourTime: mine && mine !== clock ? mine : null,
  };
}

/** "Sat, Nov 21, 2026", on the day it names in any time zone. */
export const longMatchDate = day =>
  day
    ? new Date(`${day}T00:00:00`).toLocaleDateString('en-US', {
        weekday: 'short',
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      })
    : '';

/** Both sides have a score, and the match got far enough for it to count. */
export const hasResult = match =>
  ['completed', 'in_progress', 'forfeit'].includes(match?.match_status) &&
  match.home_score != null &&
  match.away_score != null;

export const hasShootout = match =>
  hasResult(match) &&
  match.home_penalty_score != null &&
  match.away_penalty_score != null;

const UPCOMING = ['scheduled', 'tbd'];

/** Time left to kick-off, or null once it has passed or was never set. */
export function countdownTo(match, now = Date.now()) {
  if (!match?.scheduled_kickoff || !UPCOMING.includes(match.match_status)) {
    return null;
  }
  const diff = new Date(match.scheduled_kickoff) - now;
  if (!(diff > 0)) return null;
  return {
    days: Math.floor(diff / 86400000),
    hours: Math.floor((diff % 86400000) / 3600000),
    minutes: Math.floor((diff % 3600000) / 60000),
  };
}

/** "Today · Sat, Nov 21", "Tomorrow · …", or the day on its own. */
export function kickoffDay(day, today = new Date()) {
  if (!day) return null;
  const date = new Date(`${String(day).slice(0, 10)}T00:00:00`);
  if (Number.isNaN(date.getTime())) return null;
  const midnight = new Date(today);
  midnight.setHours(0, 0, 0, 0);
  const delta = Math.round((date - midnight) / 86400000);
  const label = date.toLocaleDateString('en-US', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  });
  if (delta === 0) return `Today · ${label}`;
  if (delta === 1) return `Tomorrow · ${label}`;
  return label;
}

const localClock = iso =>
  iso
    ? new Date(iso).toLocaleTimeString('en-US', {
        hour: 'numeric',
        minute: '2-digit',
        hour12: true,
      })
    : null;

/**
 * The line of details under the hero, as [{ key, label, value }]. A value
 * nobody recorded leaves no label behind.
 */
export function matchMeta(match) {
  const tournament = match.match_type_name === 'Tournament';
  const type = match.match_type_name || 'League';
  return [
    [
      'kickoff',
      'Kickoff',
      hasResult(match) && localClock(match.scheduled_kickoff),
    ],
    ['venue', 'Venue', match.location],
    ['group', 'Group', tournament && match.tournament_group],
    ['round', 'Round', tournament && roundLabel(match.tournament_round)],
    ['type', 'Type', !tournament && type],
    ['age', 'Age Group', match.age_group_name],
    ['league', 'League', match.division?.leagues?.name],
    [
      'division',
      'Division',
      !tournament && type !== 'Friendly' && match.division_name,
    ],
  ]
    .filter(([, , value]) => value && value !== 'Unknown')
    .map(([key, label, value]) => ({ key, label, value }));
}
