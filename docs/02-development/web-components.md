# Shared web components

Use these before writing a new button, tab or empty state (SB-2225). They live in
`frontend/src/components/ui/`, work in light and dark, and have 44px touch
targets.

| Need | Use |
|------|-----|
| A button, or a link that looks like one | `AppButton`: `primary` (one per view), `secondary` (default), `quiet`, `danger` |
| A short row of choices, such as age groups | `AppChip`, inside a `role="group"` with an `aria-label` |
| Tabs that each have an address | `AppTabs` |
| A short list to pick from | `AppSelect` with `<option>`s in the slot |
| A club | `ClubCombobox` |
| A team | `TeamCombobox` |
| Another long list to search | `SearchSelect` |
| A box around one topic | `AppCard` |
| Nothing to list, loading, or failed | `EmptyState` |
| A pop-up | `ModalOverlay` |
| A club crest | `ClubLogo` (in `components/shared/`) |

```vue
<AppButton variant="primary" :disabled="saving" @click="save">Save</AppButton>
```

`type`, `disabled`, `data-testid`, `aria-*` and listeners pass through to the real
element. A submit button needs `type="submit"`.

## Choosing a club or a team

There are hundreds of each, so never list them in a plain dropdown. Use these two
(SB-2230):

```vue
<ClubCombobox v-model="clubId" :clubs="clubs" label="Club" clear-label="All clubs" />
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

Exceptions: a club's own colours (`utils/clubKit.js`), and the Instagram cards.

## Moving an existing screen

There is no big rewrite. When you change a screen for another reason:

1. Replace its buttons, selects and empty states with the ones above.
2. Delete the styles they leave behind.
3. Check it in light, dark and at phone width.

If a screen needs something these cannot do, extend the shared one when a second
screen would want it too. Otherwise keep it local.

Part of the epic *MT — Design System*.
