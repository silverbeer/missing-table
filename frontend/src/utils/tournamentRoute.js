/**
 * The Tournaments tab's URLs (SB-1767).
 *
 * `/tournaments` is the season index and `/tournaments/<id>` is one
 * tournament, so a tournament can be shared and survives a hard reload. The
 * router matches both (`/tournaments/:id?`, SB-2168); TournamentMatchCenter
 * reads `:id` to decide index vs detail (SB-2174). This builds the links.
 */

/** `/tournaments`, or `/tournaments/<id>` when an id is given. */
export function tournamentPath(id = null) {
  return id == null ? '/tournaments' : `/tournaments/${id}`;
}
