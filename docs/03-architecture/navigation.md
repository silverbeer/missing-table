# Web navigation (vue-router)

**Epic:** MT — Web Navigation (SB-2155; slices SB-2167…SB-2174)
**Code:** `frontend/src/router/` · `frontend/src/App.vue` · `frontend/src/utils/filterQuery.js` · `frontend/src/utils/rankingRoute.js`

Every tab, tournament, match, filter set and sub-view on the web has an
address. Back, Forward, reload and a shared link all show the same screen.

## The model: routes say *which* screen, App draws it

There is no `<RouterView>`. Every route renders `AppShell` (nothing), and
`App.vue` draws the screen for the route's `meta.tab`, as it did before the
router:

| `meta` | Meaning |
|---|---|
| `tab` | App's tab id (`table`, `scores`, `match-center`, `ranking`, `add-match`, `my-club`, `admin`, `chat`, `profile`, `live`), or `null` for a page outside the tabs |
| `requiresAuth` | Every tab but the Table. MT is invite-only (SB-1768) |

App's `currentTab` is a writable computed over `route.meta.tab`. Reading it
falls back to `table` when the tab isn't offered to this viewer. Assigning it
pushes the tab's path (`tabPath()`) when the route isn't already that tab.
Tab ids are kept as they were, so analytics page views did not change.

The app mounts only after the router's first navigation (`mountWhenReady`).
Mounted earlier, the router's own write of the first address would land after
App's rewrites and restore a stripped `?reset_token=` (SB-2167).

## Routes

| Address | Screen |
|---|---|
| `/` `?age=&season=&league=&division=&type=` | Table (SB-2172) |
| `/fixtures` `?team=&club=&age=&season=&division=&type=&view=` | Fixtures (SB-2172) |
| `/tournaments` | Tournaments, season index |
| `/tournaments/<id>` `?day=&age=&conf=&group=&league=&stage=&team=&view=` | One tournament ([TOURNAMENTS.md](../features/TOURNAMENTS.md#urls)) |
| `/rating` `?age=&league=` | Rating, Leaderboards ([leaderboards.md](leaderboards.md#rating-tab)) |
| `/rating/power` `?age=&team=` | Rating, Power Rating; `team` opens that team's "why" panel (SB-2173) |
| `/matches/<id>` | One match's details, drawn over the tab it was opened from (SB-2171) |
| `/add-fixture` | Add fixture |
| `/my-club` `?team=&age=` | My Club, Squad tab (SB-2222) |
| `/my-club/pitch` `?team=&age=` | My Club, the squad on a pitch (SB-2223) |
| `/my-club/golden-boot` `?team=&age=` | My Club, Golden Boot tab (SB-2222) |
| `/my-club/players/<user id>` | A player's page; the id is the player's user UUID (SB-2173) |
| `/admin/<section>` | An Admin section; one this role cannot see opens the first it can (SB-2173) |
| `/chat` | Ask (MT AI), when enabled |
| `/profile` | Profile |
| `/live`, `/live/<match id>` | LIVE tab: the one live match or the picker; or that match (SB-2173) |
| `/privacy`, `/oauth/consent` | Pages outside the tabs (full loads) |
| anything else | The Table, address kept (Google's `/auth/callback#access_token=…` lands here) |

Query values that don't parse are treated as absent, never as `0`
(`filterQuery.js`, `parseRankingQuery`).

## Links kept forever

Links already out in the world (Instagram, Fest Match of the Day cards, push
notifications, Slack, e-mail) keep working:

| Old link | Goes to | Where |
|---|---|---|
| `/ranking?…` | `/rating?…`, query and hash kept | route `redirect` (SB-2152) |
| `/?matchId=N` (any path, numeric N) | `/matches/N`, rest of the query kept, `replace` | `matchIdRedirect` in `beforeEach` (SB-2171) |
| `/tournaments/<not a number>` | the Tournaments index | TournamentMatchCenter reads `:id` |

New backend links (push, Slack ops alerts, Instagram) use `/matches/<id>`.

## Signing in (guards)

There is no route guard that blocks. A signed-out visitor to a `requiresAuth`
route sees the landing page under the login prompt, and the address stays.
`askToSignIn()` in App runs after auth init and on every route change:

- The address is stored (`storeReturnPath`, sessionStorage) so Google's
  round trip through `/auth/callback` can come back to it.
- After sign-in, `takeReturnPath(router)` returns it once. It is accepted only
  if it is a same-origin path that resolves to a real route, never `//host`
  and never the catch-all.
- Signing out on a `requiresAuth` route replaces the address with `/`.
- `/matches/<id>` renders nothing and fetches nothing while signed out.

## Views that own their address

The Table, Fixtures, Rating and Admin views keep their state in the address.
The rule is **the address wins**:

1. **Reading.** App reads the route into each view's initial props
   (`tableLink`, `fixturesLink`, `rankingLink`, `adminLink`). Each link is
   *held* while another route is on top (a match over Fixtures), so a view
   left mounted underneath never sees its props change.
2. **Writing.** The view emits what it shows (`filters-changed`,
   `view-changed`, `section-changed`). App writes it with
   `navigateOwn(tab, location, method)`:
   - **`replace`** for a filter (no history entry per click), and for the state
     a visit *opens* on (memory filling a bare `/fixtures`, the first Admin
     section of a bare `/admin`).
   - **`push`** for a different screen: a Rating sub-tab, an Admin section
     picked later, a team's fixtures, a match, a player, a live match.
3. **Remounting.** `navigateOwn` records the address it wrote, so the view's
   own navigation never remounts it. Any *other* navigation to that tab with a
   different address (Back, Forward, a link) bumps the view's `:key`
   (`linkKeys`), and it mounts fresh from the new address.

**Filter memory fills the gaps** (`useFilterMemory`, SB-1112). A field the
address names comes from the address, and a field it leaves out comes from
memory. A link that names a team means *that* team, so memory isn't read at
all. Memory is still saved on every change. Format and rules:
[filter-memory-format.md](filter-memory-format.md#on-the-web-the-address-comes-first-sb-2172).

My Club, Live and the match overlay need no remount. They follow the route
param directly (`playerId`, `selectedLiveMatchId`, `openMatchId`). The roster
stays mounted under a player (`v-show`), so Back returns to the same team.

TournamentMatchCenter predates this pattern and has its own equivalent
(SB-2170). It serialises its navigations through `navQueue`, counts them in
`ownNavigations`, and follows any route change it didn't make.

## Scroll

`scrollBehavior` leaves the scroll alone on a new navigation. On Back or Forward
it restores the saved position:

- It waits (up to 2 s) for the page to be tall enough. A tab refetches when it
  remounts, so it starts short.
- Then it *holds* the position for up to 2 s (`holdScroll`). A tab that
  paints, collapses to a loading state and paints again would otherwise have
  the browser clamp the scroll to 0. The hold lets go as soon as the viewer
  scrolls, taps or presses a key.

## Opening a match

`openMatch(router, id, { share, motw, backLabel })` pushes `/matches/<id>` with
the extras in the history entry's state, so a reload keeps them and a shared
link (which has none) shows the plain page. Closing calls `router.back()` when
there is an entry to go back to. Otherwise it replaces the address with the
tab underneath.

## Adding a route

1. Add it to `routes` in `router/index.js`, with `meta.tab` and
   `meta.requiresAuth`. A sub-view of a tab can share the tab's route name
   (optional param) or have its own name (then the tab button returns to the
   tab's root).
2. App reads the param or query; the view emits what it shows; App writes it
   back. Use `replace` for a filter and `push` for a screen.
3. Old links: never break one. Redirect it in the router.
4. Tests: `router.spec.js` for the route; an App-level test with
   `__tests__/helpers/mountWithRouter.js` (or `routerHistory.js` for
   Back/Forward) for the behaviour.
