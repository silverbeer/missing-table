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
| A long list to search | `SearchSelect`, `TeamCombobox`, `ClubCombobox` |
| A box around one topic | `AppCard` |
| Nothing to list, loading, or failed | `EmptyState` |
| A pop-up | `ModalOverlay` |
| A club crest | `ClubLogo` (in `components/shared/`) |

```vue
<AppButton variant="primary" :disabled="saving" @click="save">Save</AppButton>
```

`type`, `disabled`, `data-testid`, `aria-*` and listeners pass through to the real
element. A submit button needs `type="submit"`.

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
