# Shared web components

Use these before writing a new button, tab or empty state (SB-2225). They live in
`frontend/src/components/ui/`, work in light and dark, and have 44px touch
targets.

| Need                                                                            | Use                                                                                                                                                          |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A button, or a link that looks like one                                         | `AppButton`: `primary` (one per view), `secondary` (default), `quiet`, `danger`                                                                              |
| A short row of choices, such as age groups                                      | `AppChip`, inside a `role="group"` with an `aria-label`                                                                                                      |
| A text box, with its label                                                      | `AppField` (`label`, `for`) around `AppInput`; `multiline` for a paragraph                                                                                   |
| It worked, or it failed                                                         | `AppNotice`, `tone` `danger` or `success`                                                                                                                    |
| A pop-up with a title, fields and buttons                                       | `AppDialog` (`title`, `footer` slot); `ModalOverlay` for anything else                                                                                       |
| The top of a profile                                                            | `profiles/ProfileHero` with `HeroButton`s, in the club's colours                                                                                             |
| A section of a profile                                                          | `profiles/ProfileSection` (`title`, `action` slot); `ProfileField` for label and value                                                                       |
| One number and what it counts                                                   | `profiles/StatTile`; pass "—" for what nobody recorded                                                                                                       |
| A team's results this season                                                    | `profiles/TeamRecord`: loads and counts them, and says when there are none                                                                                   |
| What an account may do                                                          | `profiles/RoleBadge`: takes both spellings of a role                                                                                                         |
| A tick box or a radio, with its words                                           | `AppCheck` (`type="radio"` for a radio); v-model as on a plain one                                                                                           |
| A row in a list: name, line, buttons                                            | `notifications/ListRow`                                                                                                                                      |
| An admin list somebody edits                                                    | `useAdminRecords(path, {...})` (composables)                                                                                                                 |
| Seasons, age groups, leagues for a filter                                       | `useSeasons`, `useAgeGroups`, `useLeagues` (composables/useFilterLists); the rules (current season, season label, which league) in `utils/referenceLists.js` |
| What starts and stops with a session (admin counts, AI chat check, chat blocks) | `useSessionServices` (composables); landing page `LandingHero`, `InviteRequestModal`                                                                         |
| A tournament's day, team schedule, round sections, list footer                  | `tournament/DaySchedule`, `tournament/TeamSchedule`, `tournament/RoundSections`, `tournament/PageFooter`                                                     |
| The Table's selection and its requests                                          | `useStandings` (composables); its filters `table/TableFilters`; chips and notes `utils/tableLabels.js`                                                       |
| The Matches page's chips, conferences, team pickers, live rows                  | `utils/matchFilters.js`, `utils/teamPicker.js`, `useLiveRows` (composables)                                                                                  |
| Which filters the Matches page opens on (address, memory, profile)              | `utils/matchesStartFilters.js` — `earlyFilters`, `startFilters`, `rowFilters`; MatchesView applies them in `onMounted`                                       |
| The add/edit dialog for one of those                                            | `admin/AdminRecordDialog`: shows a refused save next to the form                                                                                             |
| Edit and Delete at the end of a row                                             | `admin/AdminRowActions`; `keep-because` turns Delete off and says why                                                                                        |
| A club or tournament logo to upload                                             | `admin/LogoPicker`                                                                                                                                           |
| Edit a match                                                                    | `MatchEditModal`, the only match editor; what is sent: `utils/matchEdit.js`                                                                                  |
| The age group one side fielded                                                  | `matches/PlaysAtSelect`                                                                                                                                      |
| A match's status or result, in a list                                           | `statusLabel`, `statusTone`, `resultText` in `utils/matchEdit.js`                                                                                            |
| Pick a starting lineup                                                          | `live/LineupManager`; the rules: `utils/lineup.js`                                                                                                           |
| What the live scorer can press                                                  | `live/LiveAdminControls`; a dialog of its own for each of goal, card, start and end                                                                          |
| Both live teams: squad, lineup, who is on                                       | `useLiveSquads` (composables)                                                                                                                                |
| Home or away                                                                    | `live/TeamPicker`                                                                                                                                            |
| Who it was: from the squad, or typed                                            | `live/MatchPlayerField`, read with `chosenPlayer` in `utils/liveScoring.js`                                                                                  |
| A button to hit with a thumb at the pitch                                       | `live/LiveButton`                                                                                                                                            |
| A player on one line, "#32 Declan M"                                            | `playerLabel` in `utils/playerLabel.js`                                                                                                                      |
| A team's squad                                                                  | `roster/RosterManager`                                                                                                                                       |
| "Are you sure?", or it worked, from a script                                    | `ask()` and `tell()` in `useMessages`; never the browser's `confirm()` or `alert()`                                                                          |
| Where one thing stands, in a word                                               | `StatusBadge`, `tone` `neutral`, `info`, `success`, `warning` or `danger`                                                                                    |
| An admin screen                                                                 | `admin/AdminPage`: name, filters, and why the list is empty, loading or broken                                                                               |
| An admin list as a table                                                        | `admin/AdminTable` (`columns`); the rows go in the slot                                                                                                      |
| "Are you sure?"                                                                 | `ConfirmModal`; `variant="danger"` only for what cannot be undone                                                                                            |
| A sign-in screen                                                                | `auth/AuthPanel`: logo, heading, form, links underneath                                                                                                      |
| Two to four views of the same thing                                             | `AppSegmented`: one joined control, such as List / Bracket / Tables                                                                                          |
| A filter that is on, with a way to clear it                                     | `ClearChip` with an `aria-label` such as "Clear stage filter: Showcase"                                                                                      |
| Tabs that each have an address                                                  | `AppTabs` (`tab` slot for a label with a chip)                                                                                                               |
| A short list to pick from                                                       | `AppSelect` with `<option>`s in the slot                                                                                                                     |
| A club                                                                          | `ClubCombobox`                                                                                                                                               |
| A team                                                                          | `TeamCombobox`                                                                                                                                               |
| Another long list to search                                                     | `SearchSelect`                                                                                                                                               |
| A box around one topic                                                          | `AppCard`                                                                                                                                                    |
| Nothing to list, loading, or failed                                             | `EmptyState`                                                                                                                                                 |
| A pop-up                                                                        | `ModalOverlay`                                                                                                                                               |
| A win, draw or loss                                                             | `ResultBadge` (`small` inside a table row)                                                                                                                   |
| A bar along the bottom with one thing to do                                     | `AppBanner`: install the app, take the new version                                                                                                           |
| A colour                                                                        | `shared/ColorInput`                                                                                                                                          |
| Positions a player plays                                                        | `shared/PositionPicker`                                                                                                                                      |
| Share a card to Instagram                                                       | `ig/CardShareDialog` (`designs`); for a match, `IgShareModal`                                                                                                |
| Turn a card into a PNG                                                          | `useCardImage` (composables): copy, download, share sheet, Safari's second tap                                                                               |
| Show a 1080-wide card on screen                                                 | `ig/CardPreview`: scales it to the width there is                                                                                                            |
| An admin posts the card shown to the Story                                      | `ig/StoryPost`; with a preview sheet of its own, `ig/StoryPostSheet`                                                                                         |
| A club crest                                                                    | `ClubLogo` (in `components/shared/`)                                                                                                                         |

```vue
<AppButton variant="primary" :disabled="saving" @click="save">Save</AppButton>
```

`type`, `disabled`, `data-testid`, `aria-*` and listeners pass through to the real
element. A submit button needs `type="submit"`.

A component used without its import is drawn as an unknown tag, with no error and
passing tests. `npm run lint` fails on it (`vue/no-undef-components`).

## Choosing a club or a team

There are hundreds of each, so never list them in a plain dropdown. Use these two
(SB-2230):

```vue
<ClubCombobox
  v-model="clubId"
  :clubs="clubs"
  label="Club"
  clear-label="All clubs"
/>
<TeamCombobox v-model="teamId" :teams="teams" label="Team" required />
```

- Search covers name and city, and a team's club. Words can be in any order;
  case and accents do not matter.
- `v-model` is the id. Choosing nothing gives `null`; `''` is accepted too.
- Typing alone changes nothing. Leaving the field puts the chosen name back, so
  what is on screen is what will be saved. Emptying the field clears it.
- `clear-label` adds a first row that chooses nothing, such as "No team".
- `@change` fires after `v-model`, and only when the choice really changed.
- The first 50 matches are listed, with a count of the rest.
- `TeamCombobox` also has `other-teams` (a side playing up, listed last and
  flagged), `allow-create`, and `label-formatter`.
- The crest and club name come from `team.club`, which `GET /api/teams` sends.
- In tests, use `openPicker` and `pickOption` from `__tests__/helpers/picker.js`.

`TournamentTeamSearch` is different: it searches one tournament on the server.

## Colours

Use the tokens: `bg-card`, `bg-surface-alt`, `text-fg`, `text-fg-muted`,
`border-line`, and `brand` / `accent` for MT's own colours. They switch with dark
mode by themselves. A hard-coded colour does not.

For status, use `success`, `warning` and `danger`: `text-danger` for the words,
and `bg-danger/10` behind them. A filled red button is `AppButton` `danger`.

CI and pre-commit fail when a file gains a hard-coded colour or a Tailwind
palette class such as `bg-gray-100` (SB-2226). `npm run colours` runs the check,
and `npm run colours -- --list src/App.vue` shows what it counts in a file.

- The old ones are counted per file in `frontend/colour-baseline.json`. When a
  commit removes some, pre-commit lowers that file's count. A new file starts at
  zero. If you rename a file, move its line in the baseline by hand.
- The exceptions, with reasons, are at the top of
  `frontend/scripts/check-colours.mjs`: the Instagram cards, clubs' own colours
  and Google's logo.
- Allowed everywhere: white text on a filled background, and translucent black
  for shadows and scrims.

### Changing a colour

All of MT's colours are in `frontend/design/colours.json` (SB-2227), light and
dark, with what each is for. Change it there, then run `npm run colours:build`.

| Where   | How it gets the colours                                          |
| ------- | ---------------------------------------------------------------- |
| Web     | `src/colours.css` is generated, with Tailwind's names for them   |
| Android | copy `frontend/design/MtColours.kt` into `ui/theme`              |
| iOS     | copy `frontend/design/MtColours.swift` into `App/Sources/Shared` |

`npm run colours`, in CI and pre-commit, fails when a generated file does not
match. It cannot see the app repos: after a change, copy the files over there.
A new semantic colour gets its Tailwind class (`bg-<name>`) from the same build.

## What covers what

Never pick a z-index number for a dialog. Use a layer (SB-900), lowest first:

| Layer           | For                                   |
| --------------- | ------------------------------------- |
| `z-sticky`      | bars that stay while the page scrolls |
| `z-nav`         | the header and its menu               |
| `z-banner`      | install, update and connection bars   |
| `z-overlay`     | dialogs and sheets                    |
| `z-overlay-top` | a dialog opened from another dialog   |
| `z-toast`       | short messages, above everything      |

In CSS: `z-index: var(--z-overlay)`. Inside one component, 1 to 20 is fine; a
test fails on anything higher. The values are in `src/style.css`.

A layer only works if no parent has a lower one. A dialog inside a sticky bar
stays under the nav, so put it in `<body>` with `Teleport`. `ModalOverlay` does.

## Moving an existing screen

There is no big rewrite. When you change a screen for another reason:

1. Replace its buttons, selects and empty states with the ones above.
2. Delete the styles they leave behind.
3. Check it in light, dark and at phone width.

If a screen needs something these cannot do, extend the shared one when a second
screen would want it too. Otherwise keep it local.

Part of the epic _MT — Design System_.
