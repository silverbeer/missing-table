# Security Implementation Guide

This document describes the security measures implemented in the Sports League Management application.

## Overview

The application implements multiple layers of security:
1. **Authentication**: JWT-based authentication via Supabase
2. **Authorization**: Role-based access control (RBAC)
3. **Rate Limiting**: Protection against abuse and DDoS
4. **CSRF Protection**: Prevention of cross-site request forgery
5. **Secret Management**: Environment-based configuration

## 1. Environment Configuration

### Required Environment Variables

Create a `.env` file in the backend directory with the following variables:

```bash
# Supabase Configuration
SUPABASE_URL=your_supabase_project_url
SUPABASE_ANON_KEY=your_supabase_anon_key
SUPABASE_SERVICE_KEY=your_supabase_service_key
SUPABASE_JWT_SECRET=your_supabase_jwt_secret

# Security Configuration
CSRF_SECRET_KEY=generate_a_random_32_char_string
ENVIRONMENT=development  # or 'production'

# Optional: Redis, so one rate limit holds across all backend pods.
# Set it or do not — there is no separate on/off flag; an unset or
# unreachable Redis falls back to per-pod in-memory counting.
REDIS_URL=redis://localhost:6379
```

### Generating Secure Secrets

Generate secure random strings for secrets:

```bash
# Generate CSRF secret key
python -c "import secrets; print(secrets.token_urlsafe(32))"

# For Supabase secrets, use the Supabase dashboard or CLI
npx supabase status
```

## 2. Rate Limiting

**Credential endpoints and posting to live chat.** Everything else is
unlimited, on purpose.

| Endpoint | Limit |
|---|---|
| `POST /api/auth/login` | 5 per minute |
| `POST /api/auth/signup` | 3 per hour |
| `POST /api/auth/forgot-password` | 3 per hour |
| `POST /api/auth/reset-password` | 3 per hour |
| `POST /api/matches/{id}/live/message` | 10 per minute **per user** (SB-1309) |

This section used to describe public (100/min), authenticated (30/min) and
admin (100/min) tiers as well. None of them were ever in effect — the
middleware and every decorator were commented out — so the document
described a stricter world than the one that existed, which is worse than
saying nothing (SB-640). It now lists what the code enforces and nothing
else.

### Why there are no global limits

`SlowAPIMiddleware` exists to apply blanket `default_limits` to every
request. The old configuration set 200/hour and 50/minute, which the product
itself breaches: the LIVE tab polls while a match is being scored, and
ingest posts fixtures in bulk. Enabling it would have read as an outage.
Limits are applied per route with `@rate_limit(...)`, which needs no
middleware.

### Why the key is the forwarded IP

Behind the ingress every request arrives from one address. Keying on the
socket peer (slowapi's default `get_remote_address`) would put every user
into a single bucket, so five failed logins anywhere would lock out
everyone. `rate_limiter.client_key` reads `X-Forwarded-For` first, matching
`get_client_ip` in `app.py`. Both must stay in step.

Live chat is the exception: a crowd of parents on one stadium Wi-Fi shares an
address, so `rate_limiter.user_key` buckets by the token's `sub` instead. It
does not verify the signature itself — the endpoint's auth dependency has
already refused a bad token before slowapi counts the request.

### Redis

Set `REDIS_URL` and one limit holds across every backend pod. Without it
each pod counts on its own, so the effective limit is (pods x limit) — still
a limit, just a looser one. Reachability is checked once at import; an
unreachable Redis falls back to in-memory with a warning rather than failing
every login.

### Adding a limit

```python
@app.post("/api/endpoint")
@rate_limit("10 per minute")
async def endpoint(request: Request):  # the Request parameter is required
    pass
```

Anything added to `RATE_LIMITS` must also be applied to a route, or it is
decoration again. `tests/unit/test_rate_limiting.py` asserts the auth routes
carry one.

## 2a. Password Policy

Set wherever a password is chosen — signup and reset — and never at login,
so an existing weak password can still authenticate long enough to be
rotated.

- Minimum 8 characters, maximum 72 bytes (bcrypt truncates past that, so
  longer is not stronger, and hashing an unbounded string on a public
  endpoint is a free CPU sink).
- Rejects common bases after stripping decorative digits, so `soccer123!`
  fails on `soccer`.
- Rejects a password that is only digits and symbols (`12345678`) or one or
  two repeated characters (`abababab`).
- Rejects a password containing the account's own username.

No composition rules and no expiry, following NIST SP 800-63B: forcing a
symbol turns `password` into `Password1!` and buys nothing. The list lives
in `backend/constants/passwords.py`.

Reset previously accepted six characters, which made it the way around
whatever signup asked for.

**Why 8, not 12 (SB-2080).** The floor was 12 from SB-640 until 2026-12-08,
when it was lowered by owner decision because invitees were stalling on the
signup form. This is knowingly below NIST SP 800-63B-4, which asks for 15
characters when a password is the only factor, as it is here. The blocklist
and the digits-only rule carry more of the weight at 8.

**On the form.** Signup and reset state the rule in the placeholder and under
the field, count characters as they are typed, and offer show/hide
(`PasswordInput.vue`). There is no native `minlength`: the browser tooltip it
raised blocked submit silently on mobile, so the form checks the length itself
and shows its own error. `autocomplete` is `new-password` on signup and reset
and `current-password` at login, so password managers generate and fill.

## 2b. Live Chat Moderation (SB-1309)

App Store guideline 1.2 asks apps with user-generated content to filter it,
let users report and block, eject abusers and respond promptly. Live match
chat (`match_events` rows with `event_type='message'`) is that content.

| Need | Where |
|---|---|
| Filter | `services/content_filter.py` — word list, per word (never substring, so Scunthorpe/Dickson/Cockburn pass); `POST /live/message` answers 422. Rejections are logged with a hash prefix and length, never the text. |
| Report | `POST /api/matches/{id}/live/events/{event_id}/report` → `content_reports` (text snapshotted: chat expires after 10 days); also blocks the author for the reporter. |
| Block | `POST/DELETE /api/users/{id}/block`, `GET /api/users/me/blocks` → `user_blocks`. `/live` and `/live/events` drop blocked users' chat messages — only messages, never goals or cards. |
| Eject | Admin `PATCH /api/admin/content-reports/{id}` with `ban_user` sets `user_profiles.chat_banned_at`; posting then answers 403. |
| Respond | Each report sends a Telegram alert to `MT_ADMIN_TELEGRAM_CHAT_ID` (capped by `MT_REPORT_ALERT_MAX_PER_HOUR`, default 10) and counts in the admin attention badge. Review queue: `GET /api/admin/content-reports?status=pending`. |

Both tables are service-key only (RLS on, no client grants), like
`match_events` since SB-1247.

**Clients cannot read chat at all (SB-1329).** `match_events_select_policy`
hides `event_type = 'message'` rows from every client role, so neither
PostgREST nor Realtime hands chat to anyone holding the public anon key. The
API (service key) is the only reader, and it applies blocks. Goals, cards,
subs and status changes stay readable and keep streaming over Realtime.

Chat reaches clients through a doorbell instead: `live_chat_signals` holds one
content-free row per match (`match_id`, `changed_at`). `MatchEventDAO` touches
it whenever a message is posted or deleted (`ring_chat`), clients subscribe to
it over Realtime, and on each ring re-read `GET /api/matches/{id}/live/events`
(web: `useLiveMatch.refreshChat` + `mergeEventWindow`; iOS: `MatchRealtime`
refreshes on any change). Ringing is best-effort: a failure is logged, never
fails the post.

The web client still filters blocked authors itself as a backstop (SB-1324):
`useBlockedUsers` loads `GET /api/users/me/blocks` at sign-in, clears it at
sign-out, and adds an author the moment a report or block succeeds;
`LiveMatchView` renders `visibleEvents()` from `utils/chatSafety.js`, which
drops chat (only chat) from anyone on that list.

### Clients

| Surface | Web (SB-1324) | iOS (mt-ios #36) |
|---|---|---|
| Report / Block | on other people's messages in `ActivityStream`; Delete on your own | long-press menu |
| Chat rules | one-time prompt before the first post, remembered per user in `localStorage` | `@AppStorage("chatRulesAccepted")` |
| Refused post | 422 / 403 / 429 worded by `chatPostErrorMessage()`, draft kept | `ChatPostError` |
| Blocked users | Profile → Support & Safety (`SupportSafetyCard`), with a support link | Profile → Support & Safety |
| Review queue | Admin → Access → Content Reports (`AdminContentReports`): pending first; dismiss, delete message, delete & ban | — |

There is no unban endpoint yet.

## 3. CSRF Protection

### How It Works

1. Server generates a CSRF token and sets it as an HTTP-only cookie
2. Frontend fetches the token and includes it in headers for state-changing requests
3. Server validates the token on POST, PUT, DELETE, and PATCH requests

### Frontend Integration

The frontend automatically handles CSRF tokens:

```javascript
// Tokens are automatically included in API requests
const response = await authStore.apiRequest('/api/endpoint', {
  method: 'POST',
  body: JSON.stringify(data)
});
```

### Exempt Endpoints

The following endpoints are exempt from CSRF protection:
- `/api/auth/login`
- `/api/auth/signup`
- `/api/auth/refresh`
- Documentation endpoints (`/docs`, `/redoc`)

## 4. Authentication & Authorization

### User Roles

The application supports four user roles:
- **admin**: Full system access
- **team-manager**: Can manage their assigned team
- **team-player**: Can update their own profile
- **team-fan**: Read-only access (default)

### Invite-only: every route needs a login (SB-1768)

Missing Table is invite-only. No club, team, player or match data is served to
a caller who is not logged in, so every API route depends on
`get_current_user_required` (user JWTs and service-account tokens) or
`get_ai_user`, directly or through `require_admin` and friends. A missing token
is `401 {"detail": "Not authenticated"}`; a bad or expired one is `401`.

There is no optional auth on data routes. The test partition (SB-85) still
applies once logged in: `viewer_sees_test_content(user)` decides whether test
leagues, tournaments and matches are included. A test league, or an inactive
or test tournament, is `404` by id to a viewer who cannot see it, the same as
one that does not exist (`/api/leagues/{id}`, `/api/tournaments/{id}` and its
`/matches`, `/filters`, `/motd`). Test users see test tournaments but not
inactive ones; only admins open an inactive tournament by id, and admin
tournament management (`/api/admin/tournaments*`) still reaches them.

The only routes reachable without a login, and why:

| Route | Why it is public |
|-------|------------------|
| `POST /api/auth/signup`, `/login`, `/forgot-password`, `/reset-password`, `/oauth/callback`, `/refresh` | Getting, recovering or renewing the login itself |
| `GET /api/auth/username-available/{username}` | The signup form checks a name before the account exists |
| `GET /api/csrf-token` | The login form needs it |
| `GET /api/invites/validate/{invite_code}` | An invitee checks their code before signing up |
| `POST /api/invite-requests` | A visitor asks for an invite; writes only, returns no data |
| `POST /api/webhooks/email/inbound` | Mail provider webhook, verified by its own signature |
| `GET /api/push/vapid-public-key` | A public key, needed to subscribe a browser to push |
| `GET /api/version` | Build version in the footer |
| `GET /api/share-cards/public/{key}.jpg` | Instagram downloads a card without a login (SB-2017). Serves only a card parked under a random 256-bit key for one hour; names nothing but the key |
| `GET /api/share-cards/public/{key}.mp4` | Instagram downloads a reel's video without a login (SB-2179). Same random key and one-hour life as a card, under its own Redis prefix, so neither route serves the other's |
| `GET /health`, `/health/full`, `/metrics` | Probes and Prometheus |
| `GET /api/motw` | **Temporary (SB-1863):** sb-agents MOTW readers call it without a token; real picks only. Moves behind login once they send one |

`/mcp` (when enabled) verifies its own tokens. FastAPI's `/docs`, `/redoc` and
`/openapi.json` are served everywhere except production (`ENVIRONMENT=production`,
see `api_docs_urls` in `app.py`), because the schema maps every route. Tooling
reads the schema in process (`app.openapi()`, `app.routes`) or from a local
server, so nothing depends on the live endpoint.

Invite codes are sign-up credentials and reveal the invite's team, club and
player, so they never reach the logs. Log `invite_code_ref(code)` instead (a
sha256 prefix, from `services/invite_service.py`). The access log records the
matched route template (`/api/invites/validate/{invite_code}`), not the raw
path; an unmatched path has any invite code replaced by its ref
(`loggable_path` in `middleware/trace_middleware.py`).

`backend/tests/unit/test_route_auth_guard.py` walks every route in the app and
fails CI on any route that neither requires a login nor appears in its
`PUBLIC_ROUTES` list. Websocket routes are checked the same way, and a route
type the walk does not recognise fails rather than being skipped. That list must match the table above. Adding a route to it
is a decision for review, and it needs a reason.

### Signup needs an invite, and only creates accounts (SB-1864)

`POST /api/auth/signup` refuses a request with no `invite_code` exactly as it
refuses a bad one: `400 "Invalid or expired invite code"`. The field stays
optional in `UserSignup` so a missing code is the endpoint's 400, not a 422.

Signup never touches an existing account. A taken username is a plain
`400 "Username is already taken"`: the invite stays pending and no profile is
written. (It used to rewrite that account's role, team and club from the
invite and redeem it, with no password check — any invite could demote any
user, the sole admin included. Supabase's "User already registered" error took
the same path; it now gets the same 400.) Unexpected errors return a generic
message; the exception text is logged, never sent.

An existing user does not change role or team through an invite: signup only
creates accounts, and the web app's hint on a taken username says to sign in
and ask a club admin or MT admin for a role or team change. (A signed-in
accept flow is tracked separately in SB-1867.) A signed-in user opening
`?code=` sees nothing new.

Other signup refusals:

- An invite addressed to an email must match the signup email, compared
  trimmed and case-insensitively; the refusal is `400 "This invite was sent to
  a different email address"` and names no address.
- An email another profile already holds is refused before the auth user is
  created, with the same generic `400` as any failed creation ("Could not
  create the account. If you already have one, sign in instead.") so the
  response does not confirm the address has an account. If the profile write
  itself fails (e.g. the unique `lower(email)` index wins a race), the new
  auth user is deleted and the invite is never redeemed.

Redemption is the atomic claim. `InviteService.redeem_invitation` returns a
`RedeemResult`: the `invitations` update is guarded on `status = 'pending'`, so
of two concurrent redemptions only one updates a row (`REDEEMED`); the other
gets `UNAVAILABLE`. A database failure is `ERROR`, which says nothing about who
holds the invite. What signup and the OAuth callback do with each:

| Result | Password signup | OAuth signup |
|--------|-----------------|--------------|
| `UNAVAILABLE` (lost race) | delete the new auth user, then its profile; `400 "Invalid or expired invite code"` | restore the trigger stub (or delete the inserted profile); `400` |
| `ERROR` | keep the account (the invite may still be pending); generic `500` | keep the profile; generic `500` |

Once the claim succeeds, a failed follow-up (team manager assignment, roster
link) is logged and the result is still `REDEEMED` - the invite is used.

The OAuth callback's "account already exists" error no longer includes the
username.

### A role change can take up to 60 s outside the API (SB-2286)

Authentication caches each user's profile (role, team, club, chat ban) in
Redis for 60 s. Changes made through the API clear it at once. Changes made
anywhere else, `scripts/manage_users.py` or SQL in the Supabase dashboard,
reach requests within 60 s. **To cut off access immediately, demote, ban or
delete the user through the admin UI or API, not a script.**

Details: [api-performance.md](../02-development/api-performance.md#the-signed-in-users-profile).

### Row Level Security (RLS)

Database-level security is enforced via Supabase RLS policies:
- Users can only view their own profile
- Team managers can only edit their team's data
- Admins have full access
- Public data (teams, games) is readable by all

## 5. Security Best Practices

### Development

1. **Never commit secrets**: Use `.env` files and add them to `.gitignore`
2. **Use HTTPS**: Always use HTTPS in production
3. **Keep dependencies updated**: Regularly update packages for security patches
4. **Input validation**: Validate all user inputs using Pydantic models

### Deployment

1. **Environment separation**: Use different secrets for dev/staging/production
2. **Monitoring**: Set up logging and monitoring for security events
3. **Backup**: Regular database backups with encryption
4. **Access control**: Limit database and server access

### Security Headers

Consider adding additional security headers in production:

```python
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from secure import SecureHeaders

# Only allow specific hosts
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["example.com"])

# Add security headers
secure_headers = SecureHeaders()
```

## 6. Incident Response

### Suspected Security Breach

1. Immediately revoke all JWT secrets
2. Force all users to re-authenticate
3. Review access logs for suspicious activity
4. Update all secrets and API keys
5. Notify affected users if required

### Regular Security Audits

1. Review rate limiting effectiveness
2. Check for unusual access patterns
3. Update dependencies for security patches
4. Test authentication and authorization flows
5. Verify CSRF protection is working

## 7. Testing Security

### Manual Testing

1. Test rate limits:
```bash
# Should be rate limited after 5 attempts
for i in {1..10}; do
  curl -X POST http://localhost:8000/api/auth/login \
    -H "Content-Type: application/json" \
    -d '{"email":"test@example.com","password":"wrong"}'
done
```

2. Test CSRF protection:
```bash
# Should fail without CSRF token
curl -X POST http://localhost:8000/api/teams \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{"name":"Test Team"}'
```

### Automated Security Scanning

Consider using tools like:
- **OWASP ZAP**: Web application security scanner
- **Bandit**: Python security linter
- **npm audit**: JavaScript dependency scanner

## Support

For security concerns or questions, please contact the development team or create a private security issue in the repository.
