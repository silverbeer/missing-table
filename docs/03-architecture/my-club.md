# My Club

One club's teams, each with its squad and Golden Boot (SB-2222).
Page: `frontend/src/components/profiles/TeamRosterPage.vue`, parts in
`frontend/src/components/myclub/`. Rules: `backend/my_club.py`,
`frontend/src/utils/myClub.js`, `frontend/src/utils/clubKit.js`.

## Teams, leagues and age groups

A club can hold several teams in different leagues. `GET /api/clubs/{id}/my-club`
returns them in league order:

- The **league** comes from the team's registrations (`team_mappings` → division
  → league). A child league counts as its parent, so Flex is Homegrown.
- **Age groups** are the registered ones plus any the team played at this season.
  Tournament-only teams have matches and no registration.
- The **conference** belongs to the age group. `teams.division_id` is not used: it
  is empty for many teams and wrong for some.
- Teams only in a league that has ended, or with no age group, are hidden while
  the club has another team.

The page opens what the address names, else the viewer's own team, else where
there is a squad. With one team and one age group there is no picker.

## The squad

`GET /api/teams/{id}/squad?age_group_id=` returns everyone in this season's
`players` rows, plus players who joined by invite and have no row yet.

- **Own club only**, admins any club. It names minors.
- Names are first name and last initial. A player with an account shows the
  display name they chose.
- `squad: null` means nobody has added one. A failed read is a 500, never an
  empty squad.

Who may see what across clubs is still to be designed (SB-2224). Until then
`/api/teams/{id}/roster` and `/stats` answer for any team.

### Card backs

Tapping a card turns it to that player's apps, starts, goals and assists: this
season, every match. The numbers come from `/api/teams/{id}/stats`, read when the
first card is turned because it is the slowest read on the page. A number nobody
on the team has is not being recorded, so it shows as a dash and never as 0.

### The pitch

`GET /api/teams/{id}/usual-lineup?age_group_id=` (own club only) gives the player
with the most starts in each position, from lineups saved for matches that were
played this season.

- Only lineups in the most used formation count, so a position means the same
  thing in each.
- A player is placed once, where they have started most. Level goes to the latest
  start. Players who have left the squad are skipped.
- `lineup: null` means nobody saved one.

The page offers the pitch only when at least half the positions are known.
Otherwise it shows the cards, also at `/my-club/pitch`.

## Club colours

My Club and My Profile wear the club's two colours, the darker behind the text
and the lighter as an edge (SB-2231). Clubs still on the seeded grey get colours
read from their crest. With no readable crest, or no club, they are MT's own.

`useClubKit(club)` in `frontend/src/composables/` decides them. It gives the page
`--club-fill`, `--club-ink` and `--club-trim`; primary buttons and selected chips
use those where they exist. The ink is whichever of white and near-black reads
better on the fill. A club's colour is never used for text on a card, where it
may not be readable.
