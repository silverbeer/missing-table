# Notification Setup Guide

**Status:** Shipped (SB-810, SB-813) | **Entry points:** install banner, Follow button, Profile → Notifications, first login

Guides a user — especially on iPhone — from "logged in" to "a push actually arrives on my phone".

## Why this exists

A real user tapped the blue "Install Missing Table" banner on their iPhone and nothing happened. Investigating that surfaced a bigger problem: getting a match notification onto an iPhone took **three prerequisites**, each living in a different part of the app, with nothing connecting them and nothing telling the user they existed.

| Wall | What the user did | What the app did |
|------|-------------------|------------------|
| 1 | Tapped **Follow** on a team | Saved a follow record, turned green. No push code runs here at all. |
| 2 | Waited for alerts | Nothing. Push opt-in lives in Profile → Notifications and nothing pointed there. |
| 3 | Found Profile → Notifications | "Install to your home screen first" — pointing back at the banner from Wall 0. |

The banner at the centre of it (`IosInstallTooltip.vue`) had **no click handler**: a filled blue card with `role="dialog"` whose only interactive element was the `×`.

## The constraint that shapes everything

**iOS has no programmatic install API.** `beforeinstallprompt` is Chromium-only; Apple never shipped it. No web page on iOS — in any browser — can open Add to Home Screen. And since iOS 16.4, Web Push works *only* from a home-screen-installed app; a browser tab cannot subscribe.

So on iPhone the app cannot install itself and cannot ask for notifications until the user has installed it by hand. All it can do is **teach the manual steps accurately**. That is what this feature is.

Two consequences worth knowing:

- **Every iOS browser is WebKit**, so Safari, Chrome, Firefox and Edge on iPhone all have the identical install requirement. Only the *location of the Share control* differs. Detection must therefore be `isIos()`, not `isIosSafari()` — the old Safari-only check meant iPhone users on Chrome saw no banner at all.
- **iOS hides `PushManager` outside standalone mode.** A naive support check therefore reports "your browser doesn't support notifications" to an iPhone user who is two taps from working push. The honest answer is "install it first", and the code special-cases this.

## The state machine

`frontend/src/composables/useNotificationSetup.js` is the single answer to "what does this user still have to do".

| Step | Condition | Applies to |
|------|-----------|-----------|
| `install` | `isIosNonStandalone()` | iOS only |
| `blocked` | permission denied | all |
| `enable` | no browser permission / no backend subscription | all |
| `follow` | zero followed teams | all |
| `done` | none of the above | all |
| `unsupported` | no Web Push, and **not** an iOS tab | desktop / old browsers |

State is **derived live on every read, never from a stored "onboarding complete" flag**. A user who revokes permission, deletes the home-screen icon, or signs in on a second device genuinely *is* back at an earlier step, and the guide has to say so.

Two details that are easy to get wrong:

- Follow-count comes from `followedTeamIds` (updated optimistically), not `follows` (waits for the background refetch). Using the slower one makes the guide tell someone to "follow a team" one tick after they did.
- `enable` is considered done only when the **backend** confirms a subscription, not when `Notification.permission` flips to granted. Trusting permission alone caused SB-52 — an "enabled" pill over a backend with no subscription.

## Surfaces

| Component | Role |
|-----------|------|
| `InstallBanner.vue` | Bottom banner on iOS-not-installed. Explicit **"Show me how"** button — replaces the unclickable `IosInstallTooltip`. |
| `NotificationSetupGuide.vue` | The teaching surface. Bottom sheet on mobile, modal on desktop. Shows the whole three-step checklist plus detail for the current step. Mounted globally in `App.vue`. |
| `FollowButton.vue` | Shows an "Alerts aren't on yet — set up" chip while following without live push. Opens the guide on the user's **first ever** follow. |
| `NotificationsCard.vue` | The iOS gate now carries a "Show me how" button instead of dead-ending. |
| `App.vue` | On first authenticated visit on a touch device, offers the guide once. |

### Where people follow a team (SB-1921)

- **Match page:** a Follow button under each team in the hero, for that squad
  (the match's age group). Marked `data-html2canvas-ignore`, so Copy
  Scoreboard leaves it out of the image.
- **Fest (large tournament) page:** `TournamentFollowPrompt.vue` under the
  tournament header. With a team selected, it is that squad's Follow button;
  with none, and the viewer follows nobody yet, a nudge to search for their
  team (dismissible per tournament, `mt.followPrompt.dismissed.<id>`).
- Both carry **Notification settings**, which fires
  `mt:open-notification-settings` (`utils/notificationSettings.js`); `App.vue`
  closes any open match, shows Profile and scrolls to the Notifications card.
  There is no router, so a deep component cannot switch tabs itself.
- The copy promises what is true: followers always get the final score (it
  fires from imported results too); kickoff and goals need the match to be
  live-scored.
- A follow that fails says so under the button instead of sitting on
  "Follow".
- A squad can be followed at any age the team **plays**: registered there
  (`team_mappings`) or with a match there. The second covers tournament
  squads — a pro academy's U15 side plays the Fest at U15 though its league
  registration is U16, and following it used to fail with "That team doesn't
  play in that age group."


## Install instructions

`getInstallSteps()` in `frontend/src/utils/pwa.js` returns per-browser steps. The middle step is flagged `emphasis: true` and rendered with an amber rail, because it is where users give up:

> **"Add to Home Screen" is below the fold.** In Safari's share sheet you must scroll past the row of apps and past Copy and Add Bookmark. It looks like the option doesn't exist.

Safari points at the **bottom toolbar** (with a note to tap the bottom edge if it's hidden after scrolling); Chrome/Edge/Firefox point at their own `⋯` menu.

## Anti-nag rules

Being wrong here means pestering someone on every visit, which is worse than them never finding the guide.

- The banner and the guide **share one dismissal record** (`mt.notificationSetup.promptDismissedAt`, 30 days). One "not now" silences both.
- The unprompted first-login offer waits for the follows list to load — an unloaded list looks identical to an empty one, and would prompt a user who is already set up.
- The follow-triggered modal fires only on the **first ever** follow. Later follows get the persistent chip instead.
- Closing the guide *after* completing setup records no dismissal — there is no future nag to mute.
- The legacy `mt.iosInstallTooltip.dismissedAt` key is deliberately ignored: dismissing a dead-end banner says nothing about whether a working one is wanted.

## Testing

| File | Covers |
|------|--------|
| `__tests__/utils/pwa.spec.js` | iOS detection across browsers, per-browser install steps, the emphasised step |
| `__tests__/composables/useNotificationSetup.spec.js` | every state, the iOS-tab-is-not-unsupported regression, permission revoke, anti-nag gating |
| `__tests__/components/InstallBanner.spec.js` | shows on all iOS browsers, real action button, shared dismissal |
| `__tests__/components/NotificationSetupGuide.spec.js` | correct step detail, per-browser copy, backend re-read after enable |
| `__tests__/components/FollowButton.alerts.spec.js` | the honesty chip, first-follow-only prompt, no prompt on unfollow or failure |
| `__tests__/composables/useInstallPrompt.spec.js` | event capture, infobar suppression, single-use enforcement, `appinstalled` |
| `__tests__/components/InstallBanner.android.spec.js` | native vs instructional mode, no false "install required" claim, desktop exclusion |

## Android and desktop (SB-813)

The mirror image of the iOS problem. There, no install API exists and we hand-write instructions. Here, Chromium fires `beforeinstallprompt` and hands us a working one — MT just never used it, so Android users got no install offer at all.

`frontend/src/composables/useInstallPrompt.js` captures the event, suppresses Chrome's own mini-infobar, and stashes it for replay on a user gesture. Two constraints from the API shape the code:

- **`prompt()` requires a user gesture**, so the event is stored rather than fired on arrival.
- **Each event is single-use.** It's discarded *before* awaiting `userChoice`, so a double-tap can't replay a spent event.

Listeners attach at module load and `main.js` imports the module directly, because the event fires early in page life and is offered once — a listener registered after mount can miss it.

### Install is optional here, and the UI has to say so

Push works in a normal Chrome tab on Android. Presenting install as a prerequisite would invent a barrier Google doesn't impose and make setup look longer than it is.

So outside iOS the install step is marked `required: false`, labelled "(optional)", and **never folded into `currentStep` or `isComplete`** — a user with notifications on and a team followed is "all set" whether or not they installed. The guide's install offer says outright that notifications work either way.

The pitch differs accordingly:

| | iPhone | Android |
|---|---|---|
| Banner headline | "Want live match alerts?" | "Add Missing Table to your phone" |
| Why install | It's the only way to get notifications | The home-screen icon itself |
| Button | "Show me how" → instructions | "Install" → native prompt |
| Checklist | 3 steps, install required | 2 steps + optional install |

The banner's native path is gated to touch devices. Chromium offers the event on desktop too, but a fixed bottom banner on a laptop is noise — the guide still carries the offer there.

### Push payloads are identical

`backend/notifications/web_push_sender.py` has no platform branching. Same VAPID Web Push, same payload, every device. Only the *setup instructions* differ.

## Native iOS app (APNs, SB-1236)

The native iOS app (`com.missingtable`) does not use Web Push. It registers its APNs device token with
`POST /api/users/me/apns-devices` (`device_token` hex, `environment` `sandbox` for Xcode builds or
`production` for TestFlight/App Store); `GET` lists and `DELETE /{id}` revokes. Tokens live in
`apns_devices`, unique per token — re-registering moves a token to the signed-in user.

The dispatcher runs a second fan-out after Web Push: same followers (team follows, plus bracket follows at
fulltime), same per-event preferences, same payload, sent by `backend/notifications/apns_sender.py`
(token auth over HTTP/2). Tokens APNs reports gone (410, `BadDeviceToken`, `Unregistered`,
`DeviceTokenNotForTopic`) are deleted. Sends are logged to `push_send_log` with `platform = 'apns'`.
`POST /api/users/me/notifications/test` sends to both web subscriptions and iOS devices.

Dormant until `APNS_KEY_ID`, `APNS_TEAM_ID` and `APNS_PRIVATE_KEY` (PEM of the `.p8`; or
`APNS_PRIVATE_KEY_PATH`) are set; `APNS_BUNDLE_ID` defaults to `com.missingtable`.

## Native Android app (FCM, SB-1463)

The native Android app registers its Firebase Installation ID (`FirebaseInstallations.getId()`) with
`POST /api/users/me/fcm-devices` (`fid`, optional `app_version` and `device_label`); `GET` lists and
`DELETE /{id}` revokes. FCM HTTP v1 addresses devices by `fid` — `Message.token` is deprecated, so the
backend never stores registration tokens. Installations live in `fcm_devices` (backend-only: RLS on, no
client grants), unique per `fid` — re-registering moves it to the signed-in user, and omitted metadata keeps
its stored value.

The dispatcher resolves followers (team follows, plus bracket follows at fulltime) and their per-event
preferences once, and shares them between the APNs and FCM fan-outs. The FCM fan-out uses the same payload,
sent by `backend/notifications/fcm_sender.py` over the FCM HTTP v1 API (`android.priority = high`,
`android.ttl = 60s`, notification channel `live_scores`). `android.notification.tag` is per match/event, so
a repeat replaces the earlier notification on the device; `collapse_key` is also set but FCM only collapses
data messages by it, not these notification messages.

The sender mints its own OAuth2 access token from the service account (RS256 JWT bearer grant) and caches
it until 5 minutes before expiry; after a failed exchange it keeps using a still-valid cached token and
waits 30 s before trying again. Installations FCM reports gone (`UNREGISTERED`, `UNREGISTERED_FID`, or
`INVALID_ARGUMENT` naming the registration token / fid) are deleted. A bare 404 or `SENDER_ID_MISMATCH` is
a project or credential problem and never prunes. If every send in a fan-out of 3 or more devices comes
back expired, nothing is pruned and `notifications.fcm_mass_expiry_suspected` is logged instead. Sends are
logged to `push_send_log` with `platform = 'fcm'`. `POST /api/users/me/notifications/test` includes Android
devices.

Dormant until `FCM_SERVICE_ACCOUNT_JSON` (the service-account key JSON; or `FCM_SERVICE_ACCOUNT_PATH`) is
set; a value that is set but unusable logs `fcm.misconfigured` once. **In prod it stays dormant until
SB-1465 lands**: that ticket's Terraform in `missingtable-platform-bootstrap` provisions the Firebase project
and service account, stores the key in AWS Secrets Manager `missing-table-app-secrets` (property
`fcm_service_account_json`), and adds the ESO mapping to secret key `fcm-service-account-json`. Until then
nothing populates the variable.

## iPhone beta invites (TestFlight, SB-1314)

Admins can tick **iPhone beta** when creating an invite (Admin → Invites). The backend then adds the
invitee's **TestFlight email** — their Apple Account address, which defaults to the invite email but
often differs — to the external TestFlight group via the App Store Connect API
(`backend/services/testflight_client.py`), and the invitation email gains an iPhone section: watch for
Apple's TestFlight email, install TestFlight, then sign up with the invite code.

Admin-only: the club-manager and team-manager invite endpoints refuse `ios_beta` with a 403.

The outcome is stored on the invitation (`testflight_email`, `testflight_status`
`pending|added|failed|removed`, `testflight_error`, `testflight_tester_id`; `NULL` status = not requested)
and shown in the admin invite list. A TestFlight failure never fails the invite; **Retry** calls
`POST /api/invites/admin/{invite_id}/testflight/retry`. A tester Apple already knows (409) is looked up
by email and added to the group. Deleting the user removes their tester from the group (best effort).

Dormant until `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_PRIVATE_KEY` (PEM of the App Store Connect API `.p8`)
and `ASC_EXTERNAL_GROUP_ID` are set — until then an iPhone beta invite records `failed` /
"App Store Connect not configured". `ASC_APP_ID` defaults to `6820504545`.
