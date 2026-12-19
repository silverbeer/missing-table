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

## Club colours

Shirts, header and podium use the club's two colours, the darker as the shirt.
Clubs still on the seeded grey get colours read from their crest, then MT's own
if the crest cannot be read.
