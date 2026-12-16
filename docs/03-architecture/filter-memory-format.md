# Filter-memory format v1 (web, Android, iOS)

**Tickets:** SB-1722 (this spec + server merge) · SB-1716 (web) · SB-1717 (Android) · SB-1718 (iOS)
**Builds on:** SB-1715 — `user_profiles.filter_memory`, `PUT /api/auth/filter-memory/{view}`

A signed-in viewer's Table and Matches filters are stored on their account, so
they follow the viewer to another device **and to another platform**. That only
works if every client means the same thing by the same field. This page is
that agreement.

## On the web, the address comes first (SB-2172)

The web Table and Fixtures also write their filters into the address, so a
reload, a shared link and Back all show the same thing:

| View | Address |
|------|---------|
| Table | `/?age=&season=&league=&division=&type=` (`type` = competition name or `qualifying`) |
| Fixtures | `/fixtures?team=&club=&age=&season=&division=&type=&view=` (`division` = comma list; `type` = match-type id, `qualifying`, `rating` or `all`) |

**The address wins; memory fills the gaps.** A field the address names is
taken from it; a field it leaves out comes from memory. A link that names a
team (Fixtures `team`/`club`/`league`, Table `league`) means *that* team, so
memory is not read at all. Memory is still saved on every change, so a bare
`/fixtures` opens where the viewer left off. Parsing and writing live in
`frontend/src/utils/filterQuery.js`; App.vue reads the address into each view's
initial filters and writes the view's `filters-changed` back with
`router.replace` (no history entry per filter change). Mobile clients are
unaffected.

## Envelope

`GET /api/auth/me` returns, under `user.profile.filter_memory`:

```json
{
  "matches": {
    "filters": { "v": 1, "savedAt": 1763160000000, "ageGroupId": 3, "competition": "qualifying", "conferenceIds": [1, 7] },
    "panel_open": false,
    "saved_at": 1763160000000
  },
  "table": { "filters": { "v": 1, "savedAt": 1763150000000, "ageGroupId": 3, "leagueId": 1, "divisionId": 1 } }
}
```

| Field | Meaning |
|-------|---------|
| `filters` | The fields below. `null` = cleared on purpose (e.g. a default age group was saved in Profile); forget the local copy if this is newer. |
| `filters.v` | Format version, `1`. Absent = written by web before this spec (see *Legacy*). |
| `filters.savedAt` | Client clock, ms, of the **last write by any client**. Restore rule: the copy with the later `savedAt` wins; a local copy wins ties. |
| `panel_open` | Filter panel open/closed. Used only when this device has no choice of its own yet. |
| `saved_at` | Time of the last write of any kind to this view (filters or panel). Not used to choose filters. |

## Fields

**Absent ≠ `null`.** Absent means *no client has set this* — use your own
default. `null` means *the viewer chose "all"*. Never write a field you do not
have a filter for, and never collapse "never chose" into "chose All".

### `matches`

| Field | Type | `null` / empty means | Web | Android | iOS |
|-------|------|----------------------|:---:|:---:|:---:|
| `ageGroupId` | int \| null | every age group | ✓ | ✓ | ✓ |
| `seasonId` | int | — | ✓ | | ✓ |
| `programLeagueId` | int \| null | every program (Homegrown + Academy) | | ✓ | |
| `competition` | string | — | ✓ | ✓ | |
| `conferenceIds` | int[] | `[]` = every conference | ✓ | ✓ | ✓ |
| `viewTab` | `"all"` \| `"myclub"` | — | ✓ | | |
| `clubId` | int \| null | no club picked | ✓ | | |
| `teamId` | int \| null | no team picked | ✓ | | |

### `table`

| Field | Type | Web | Android | iOS |
|-------|------|:---:|:---:|:---:|
| `ageGroupId` | int | ✓ | | ✓ |
| `seasonId` | int | ✓ | | ✓ |
| `leagueId` | int — top-level division (Homegrown, Academy) | ✓ | | ✓ |
| `divisionId` | int — conference | ✓ | | ✓ |
| `competition` | string | ✓ | | |

### `competition`

One of:

- `"all"` — every competition (the viewer chose All)
- `"qualifying"` — every match type flagged `counts_for_qualification` ("League + Flex")
- `"rating"` — Fixtures only: the qualifying types plus matches of tournaments flagged
  `counts_for_power_rating` ("Power Rating", SB-2186). The API marks those matches
  `in_rated_tournament`; the chip shows only when one is on screen beside League or Flex
- `"<matchTypeId>"` — one match type, its id **as a string** (`"1"`), never its name

Ids, not names: names are display text and are renamed; the combined label
("League + Flex") is built from the API and is not a key.

### `ranking`

Web only, from SB-1785. The Ranking tab stores only `panel_open` (whether its
filter panel is expanded). Its age group and league are not remembered yet, so
it writes no `filters`.

### `tournament`

Web only, from SB-1905. The last view picked on a large tournament's page. One
entry for the tournament the viewer last changed a filter on; restored only on
that tournament, and only when the page's address names no view of its own.
Every field is written each time, `null` included, so a cleared filter
overwrites the one before it. The day is deliberately not stored.

| Field | Type | `null` means |
|-------|------|--------------|
| `tournamentId` | int | — |
| `ageGroupId` | int \| null | the tournament's default age group |
| `league` | `"Homegrown"` \| `"Academy"` \| null | both leagues |
| `conferenceId` | int \| null | every conference |
| `stage` | string \| null | every stage |
| `group` | string \| null | every group |
| `groupStage` | string \| null | the group's own stage (SB-1875) |
| `teamId` | int \| null | no team picked |

Same meanings as the address-bar view (`?age=&league=&conf=&stage=&group=&gstage=&team=`,
`readTournamentQuery`), and restored through it, so a stored value is checked
exactly as a link's is.

## Rules for every client

1. **Send only your own fields.** The server merges `filters` key by key
   (`set_filter_memory`), so a PUT with `{ ageGroupId, conferenceIds }` leaves
   `seasonId` and `programLeagueId` as another client set them. Do **not** copy
   fields you loaded from `/me` into your PUT: that copy may be stale, and would
   overwrite a newer value set on another device.
2. **Always send `v: 1` and `savedAt`** inside `filters`, plus top-level
   `saved_at` (the endpoint requires it).
3. **Check every id before applying it** against the lists you fetched
   (SB-1112). A stored id is a claim about data that may have moved; one that no
   longer exists falls back to your default, never to an empty screen.
4. **Ignore fields you don't know.** Future fields are added, never renamed; a
   breaking change bumps `v`.
5. **Debounce writes** (~1.5 s) and ignore failures — the device's own copy
   already has the change.
6. **Re-read `/me` when the app returns to the foreground** (mobile), or a
   change made on the laptop is not seen until the next cold start.
7. **Clearing:** `PUT { "filters": null, "saved_at": … }` forgets every field
   for that view, for every client.

## Legacy (web before SB-1716)

Web entries written before this spec have no `v` and use web-only names. After
the server merge they can sit in the same object as v1 fields:

| Legacy web key | v1 field |
|----------------|----------|
| `divisionIds` (matches) | `conferenceIds` |
| `matchTypeId` (matches): id, `"qualifying"` or `null` | `competition`: `"<id>"`, `"qualifying"` or `"all"` |
| `matchType` (table): match-type **name**, `"qualifying"` or `"all"` | `competition` |

Readers use the v1 field when present and may fall back to the legacy key.
Writers write only v1 fields. Shared names (`ageGroupId`, `seasonId`,
`leagueId`, `divisionId`, `viewTab`, `clubId`, `teamId`) already mean the same.

## Server

- `set_filter_memory(user_id, view, patch)`: one `UPDATE`. The view's entry is
  merged with the patch; when the patch's `filters` is an object it is merged
  **into** the stored `filters` object, key by key. `filters: null` replaces it.
- Validation (`backend/filter_memory.py`): ≤16 keys; values are scalars or
  ≤50-item scalar lists; strings ≤64 chars. The backend does not interpret the
  fields.
- Only that viewer's cached profile (`mt:dao:players:profile:<id>`) is cleared.
