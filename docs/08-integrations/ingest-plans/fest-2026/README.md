# Fest 2026 Academy teams: plan-20261128T184043-a784296a

Applied to **prod** on 2026-11-28 with `mt ingest apply` (see
[tournament-team-plan.md](../../tournament-team-plan.md)).

| File | |
|---|---|
| `fest-2026-plan.json` | the reviewed plan, with the approvals as applied |
| `fest-2026-plan.applied.json` | what each action created: the only complete record of the rows (needed to undo) |
| `brackets.json` | Academy conference per club and age group, built from the assist feed `mls-next-2-academy-division-26-27` |

The `--teams` input was `match-scraper-agent scrape-event --source assist --event mls-next-fest-allstate-homegrown-division --json` (2,492 messages), not kept here.

## Review decisions

- 70 actions approved as proposed (64 Academy teams created under the club's existing row, 6 aliases).
- 10 clubs whose name ends in "Academy": team named `<Club> AD` rather than `<Club> Academy Academy`.
- 9 clubs MT had never seen created, after checking that none of the near matches is the same club.
- `Seacoast United` (Academy) aliased to Seacoast United Bedford (129): Fest's squads 9609/9611 are Bedford's in the Academy league feed.
- Held: 9 actions on clubs in a known duplicate pair (SB-1861). Not approved: Best of East / Best of West all-star sides.

Result: 83 teams and 9 clubs created, 0 refused, 0 duplicate names.

## SB-1861 follow-up (2026-12-02): the 9 held clubs

Fest and the Academy league feed share squad IDs, which settled each club:

- **4 aliases** (Academy-scoped, `league_id` 2): the Academy feed already names these squads differently and MT had the team. `Dallas Hornets` → Dallas Hornets East (1005), `Capital City SC` → Capital City North (989), `GFI Academy` → GFI Academy North (1023), `De Anza Force` → Force (1019).
- **5 club merges** (`mt club merge`, kept the club the feed names): 258→460 LA Bulls, 260→461 Los Angeles Sports Club, 261→457 LA Surf, 253→451 FC Golden State Force, 243→444 Charlotte Independence.
- **5 teams created** by `fest-2026-sb1861-plan.json` (plan-20261202T234219-54ea2c4f), rows in `fest-2026-sb1861-plan.applied.json`: teams 1359-1363. Best of East / Best of West again not approved.

A Fest re-sweep then filed all 18 matches that had been dropped since 12-01.
