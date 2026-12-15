# On-screen terminology (SB-2156)

MT's screens use British football wording, chosen so that an American parent
still understands every word. This page decides which word a new screen uses.
It covers text a person reads: screens, API error messages, `mt` CLI output,
Slack and push alerts (SB-2158), Instagram cards and captions (SB-2159). API fields, database columns, component names
and OpenAPI field descriptions (`game_date`, `roster`, `TeamRosterPage`) keep
their names.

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
| squad | roster |
| shirt number | jersey number |
| pens, "Pen: Sam R. scored" | PK |
| play-offs, quarter-finals, semi-finals | playoffs, quarterfinals, semifinals |
| FULL-TIME on a result card | FINAL, FULL TIME |
| kick-off, half-time, full-time | kickoff, kick off, halftime, full time |
| FT (a played match's status) | completed |
| pts/match, goals / match | pts/game, goals / game |
| towards | toward |
| level (a drawn score) | tied |
| squad place (an invite's player row) | roster spot |

## Keep American

| Keep | Why |
|------|-----|
| **soccer** on signed-out pages, Privacy and the site description | US parents search for "youth soccer"; in the US "football" is the NFL |
| **team manager** | the US youth role (a parent volunteer) and a login role; in the UK "manager" means the head coach |
| **vs** | understood both sides of the Atlantic |
| **0**, not "nil", on scoreboards | "nil" is fine in MT AI's replies, not where a parent glances at a score |

## Pending

- iOS app (SB-2160) and Android app (SB-2161), in their own repos.
