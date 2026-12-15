# On-screen terminology (SB-2156)

MT's screens use British football wording, chosen so that an American parent
still understands every word. This page decides which word a new screen uses.
It covers on-screen text only: API fields, database columns and component
names (`game_date`, `roster`, `TeamRosterPage`) keep their names.

## Fixture vs match

| Word | Means | Use for |
|------|-------|---------|
| **Fixture** | a match on the schedule | the Fixtures tab, Add Fixture, Schedule Fixture, "All Fixtures" |
| **Result** | a played match's score | "Fixtures & Results" (a list mixing played and upcoming), Enter Result |
| **Match** | the event itself, played or being played | Match Status, Match Detail, live match, Match of the Week, Last 5 Matches |

Never "game".

## Use

| Say | Not |
|-----|-----|
| match, matches | game, games |
| table | standings |
| P (played) | GP, MP |
| Apps, Starts (a player's) | GP, GS, Games Played/Started |
| shirt number | jersey number |
| pens | PK |
| play-offs, quarter-finals, semi-finals | playoffs, quarterfinals, semifinals |
| kick-off, half-time, full-time | kickoff, kick off, halftime, full time |
| FT (a played match's status) | completed |
| pts/match, goals / match | pts/game, goals / game |
| towards | toward |

## Keep American

| Keep | Why |
|------|-----|
| **soccer** on signed-out pages, Privacy and the site description | US parents search for "youth soccer"; in the US "football" is the NFL |
| **team manager** | the US youth role (a parent volunteer) and a login role; in the UK "manager" means the head coach |
| **vs** | understood both sides of the Atlantic |
| **0**, not "nil", on scoreboards | "nil" is fine in MT AI's replies, not where a parent glances at a score |

## Pending

- **roster → squad**: SB-2157. Both words appear today.
- Not yet reviewed: iOS and Android apps, `mt` CLI output (only Golden Boot's
  Apps/Starts, which must match the web), backend error messages, Instagram
  captions, Slack alerts.
