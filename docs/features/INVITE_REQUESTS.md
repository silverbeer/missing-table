# Invite Requests

Anyone can ask to join from the public "Request an invite" form
(`POST /api/invite-requests`). Admins review them under **Admin → Requests →
Invite Requests** (`AdminInviteRequests.vue`).

## What the form asks (SB-2001)

`InviteRequestForm.vue`; rules in `utils/inviteRequestForm.js`, mirrored by
`backend/services/invite_request_profile.py` (the server refuses with 422).

| Field | Player | Fan |
|-------|--------|-----|
| Team/Club (free text) | required | required |
| I am a (`requester_role`) | `player` | `fan` |
| Age group (`age_group` name → stored as `age_group_id`) | required | optional: one team |
| Level (`team_level`: `hg` / `ad`) | required | optional |
| Jersey number (0–99) | required | not asked |

Why: a `team_player` invite needs one exact team and the roster number; a fan
who follows one team gets `team_fan` (needs the age group), a fan of a whole
club gets `club_fan` (no age group). The age group list is fixed in the form
(U13–U17, U19): the page is logged-out and cannot read age groups. The server
resolves the name and refuses one it does not know.

**Public page wording:** the form says HG / AD, never "MLS NEXT", "Homegrown"
or "Academy". A test checks the rendered form.

Requests made before SB-2001 have these columns null ("never asked"), and
show no "who" line.

## Reviewing a request

A pending request has three actions.

| Action | What happens | Email the requester gets |
|--------|--------------|--------------------------|
| **Approve** | Opens **Invites** with the form pre-filled from the request (email, name as the note, iPhone beta and Android app if they asked; since SB-2001 also the suggested invite type — player → `team_player`, fan with an age group → `team_fan`, fan without → `club_fan` — the age group and a player's jersey number). The admin matches the club/team from the free-text Team/Club, checks the rest and creates the invite. Creating it sends `invite_request_id`, which marks the request `approved` and links it (`invitation_id`). | The invitation, with its code (plus TestFlight steps for iPhone beta) |
| **Reject** | `PUT /api/invite-requests/{id}/status` → `rejected` | A short "not approved right now" note — once; rejecting an already-rejected request sends nothing |
| **Already a user** | `PUT /api/invite-requests/{id}/status` → `existing_user` (SB-1408). For a requester who already has an account — e.g. asking again to get the iPhone beta. Closes the request; no invite. Add them to TestFlight by hand. | None |

**Who may send which invite** (SB-2273): the form offers only what the server accepts — an admin any type, Team Fan included; a club manager only Club Fan, for their own club (`inviteTypesFor` in `utils/invites.js`). A prefilled type the role may not send is left blank.

**There is no approval without an invitation** (SB-1392). The status endpoint
accepts only `pending`, `rejected` and `existing_user`; `approved` is set solely by creating the
invite. Before SB-1392, Approve only flipped the status and sent a "you're
approved" email with no code, which left the requester with no way in.

Approve still needs the admin: a request carries only free-text team ("IFA"),
and an invitation needs a real club/team. The request list shows who asked
under the team: "Player · U15 HG · #7", "Fan · U16 AD", "Fan".

**Don't link** on the pre-filled form creates the invite without approving the
request — it stays pending.

### The Android app (SB-1957)

The form has **Get the Android app** beside the iPhone beta. Its request:
- stores `wants_android`, shows an **Android** badge, and can be filtered with **Android only**;
- pre-ticks **Android app** on the invite form.

That invite carries `invitations.android_user`. Signing up with it sets
`user_profiles.android_user`, and the footer's "Install the Android app" link
appears (SB-1460). There is no second admin step. The option is admin-only,
like the iPhone beta: the manager endpoints refuse it with a 403.

## Existing users: Profile → App access (SB-1957)

A signed-in user asks for either app from the **App access** card on their
profile (`AppAccessCard.vue`). Admins decide under **Admin → Access → App
access** (`AdminAppAccess.vue`). Pending requests count in the admin nav dot.

| | User asks | Admin approves |
|---|---|---|
| **Android app** | One tap | `user_profiles.android_user = true`. The card's Install button and the footer link appear on the user's next page load. |
| **iPhone beta** | With their Apple Account email (the account email is the default) | The email is added to the TestFlight external group (`testflight_client`, SB-1314), and Apple emails them. The outcome is stored on the request. A failure never fails the approval: the row shows it with **Retry TestFlight**. |

- **Rules** (`services/app_access.py`, pure):
  - One pending request per user and app.
  - A declined request can be asked again.
  - Nobody can ask for what they already have.
  - Android access is the profile flag, however it was set.
  - iPhone access is an approved request that TestFlight took.
- **Data**: `app_access_requests`, with RLS on and no policies; the API is the trust gate.
  - The table is in the backup and restore registries and the delete-user cascade.
  - Deleting a user also removes their TestFlight testers from these requests. The tester ids are read before the rows cascade away.
- **API**:
  - `GET /api/app-access/me`
  - `POST /api/app-access/requests` — `409` with the reason when the request makes no sense.
  - Admin: `GET /api/app-access/admin/requests?status=`, and `POST .../{id}/approve|decline|testflight/retry`.

## Alerts

A new invite request or app access request notifies the admin in three ways:
- **Slack #mt-admin-new-users (SB-1959):** sb-notify events `mt.invite_request` and
  `mt.app_access_request` (`notifications/ops_events.py`). They are routed in
  `helm/missing-table/files/sb-notify/config.toml` to the `slack-mt-admin` sink,
  with `quiet_hours = false`, so they post at once at any hour. The webhook is
  `SB_NOTIFY_SLACK_ADMIN_WEBHOOK`, from secret key `sb-notify-slack-admin-webhook`
  (AWS SM property `sb_notify_slack_admin_webhook` via ESO). Until it is set,
  each send fails with a log line and nothing is held.
- **Telegram / Discord:** `notifications/invite_request_alerts.py` (SB-1313), only
  when `MT_ADMIN_TELEGRAM_CHAT_ID` or `MT_ADMIN_DISCORD_WEBHOOK_URL` is set.
- **The admin nav dot:** pending counts for both queues.

Invite request alerts carry who asked ("Player · U15 HG · #7", SB-2001) after
the team. It is built from the form's fixed choices, never free text.

## After review

| Row | Actions |
|-----|---------|
| Approved, linked invite still pending | **Resend invite** — `POST /api/invites/admin/{invite_id}/resend-email` re-sends the same code |
| Approved, linked invite expired or cancelled | **Reopen & resend** — same endpoint: the invite goes back to pending for 30 days, then the same code is emailed (SB-1962) |
| Approved, linked invite used | none |
| Rejected or already a user | **Reset** to pending (no email) |

Rows approved before SB-1392 with no invite were repaired by migration
`20261023120000_invite_requests_backfill_approved.sql` (SB-1407): linked to the
hand-made invite for the same email if one existed, removed if a newer pending
request from the same email superseded it, otherwise reset to pending.

A linked request cannot be reset or rejected (`409`): its invitation exists.
Cancel the invitation from **Invites** instead.

**Send test rejection email** (header button,
`POST /api/invite-requests/test-rejection-email`) sends the rejection template
to any address, touching no request — preview it before a real Reject.

Email failures are logged and never fail the action; the row shows the linked
invite's code, status and TestFlight state.

## Invite lifetime, cancel and resend (SB-1962)

- **An invite is open for 30 days** (`INVITE_EXPIRES_IN_DAYS`; it was 7, which
  parents who read email late kept missing).
- **A cancel says `cancelled`**, shown grey, apart from a timeout (`expired`, red).
  Before SB-1962 a cancel wrote `expired`, so older rows can't tell the two apart.
- **Admin → Invites has Resend** on every unused invite with an email (table,
  mobile card and detail modal). A pending invite is emailed as it is. An expired
  or cancelled one is reopened (pending, 30 days from now) and then emailed;
  its code is unchanged, so an earlier email's link works again. A used invite
  can't be resent. The rule is `resend_update` in `services/invite_service.py`,
  mirrored for the buttons by `frontend/src/utils/inviteResend.js`.
- **The journey suite never touches real invites.** Its prod cleanup
  (`tests/tsc/test_99_cleanup.py`) logs in as the real admin. It used to cancel
  every pending invite that admin held, which killed three real invites on
  2026-11-28. It now cancels only the invites its run recorded, plus leftovers
  that are plainly fixtures (`is_journey_invite`): addressed to `@example.com`,
  or tied to a club or team carrying the run's prefix.

## Code

- `backend/api/invite_requests.py` — submit, list, stats, reject/reset, test rejection email
- `backend/api/invites.py` — `_require_linkable_invite_request`, `_link_invite_request`, `resend-email`
- `backend/services/email_service.py` — `send_invitation`, `send_invite_request_rejection`
- `frontend/src/utils/inviteRequests.js` — request → invite-form prefill
- `backend/api/app_access.py`, `backend/services/app_access.py` — Profile → App access (SB-1957)
- `frontend/src/components/profiles/AppAccessCard.vue`, `admin/AdminAppAccess.vue`, `utils/appAccess.js`
- Tests: `backend/tests/unit/test_invite_request_review.py`, `test_invite_request_link.py`,
  `frontend/src/__tests__/components/InviteFromRequest.spec.js`
