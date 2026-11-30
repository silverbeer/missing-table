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
