# Instagram posting (SB-2017, SB-2018)

When the owner **live scores** a match, `@getmissingtable` follows along:

| Moment | Where | Card |
|---|---|---|
| Kickoff | Story | `fest` (1080x1920), preview mode: the matchup |
| Each goal | Story, 45 s after the tap | `fest`, result mode: the score so far |
| Half-time | Story | `fest`, result mode |
| End of match | Feed post with caption | `fest-post`, else `stadium` |

Stories are Fest-only: a match the `fest` card will not draw (422) gets no
Stories, quietly. The final feed post works for any competition. Nothing else
posts: not scraped results, not admin edits, not another scorer's match.

## How it works

```
end_match (live clock, by a listed scorer)          [feed post]
  → background task: notifications/instagram_posts.py
      1. claim mt:instagram:posted:{match_id}:final in Redis (once per match)
      2. card-renderer draws the card as the scorer
         ("fest-post" for a Fest match, else "stadium")
      3. PNG → JPEG, parked in Redis for 1 hour under a random 256-bit key
      4. Graph API (services/instagram.py): check the quota, create a container
         with the public URL, wait for FINISHED, publish
```

Meta downloads the image itself, so it needs a **public JPEG URL**:
`GET /api/share-cards/public/{key}.jpg`. This is the one public route that
serves a card, and the only one listed in `PUBLIC_ROUTES` for it. It serves
only what was parked, and the link is dead after an hour.

The caption reuses the Fest feed's title and details (`ops_events.py`), plus
`INSTAGRAM_CAPTION_SUFFIX` (default: "Scores, tables and brackets at
missingtable.com").

A failure releases the claim and posts `mt.instagram_failed` to Slack
`#mt-admin-new-users` (sb-notify). **To retry the final post, reopen the match
and end it again.** A failed Story is not retried: the moment has passed.

### Stories (SB-2018)

- Claimed once per moment: `mt:instagram:posted:{match_id}:story:kickoff`,
  `…:halftime`, `…:goal:{event_id}`. Each goal posts once.
- **Undo protection.** A goal Story waits `GOAL_STORY_DELAY_SECONDS` (45 s),
  then posts only if the goal event is not soft-deleted. A mis-tap undone in
  that window never reaches Instagram. A goal undone later stays posted.
- **Quota reserve.** Stories stop when 10 or fewer of the 100 daily posts are
  left (`STORY_QUOTA_RESERVE`), so final-score posts still go out. Hitting the
  reserve is logged (`story_quota_reserve`), not alerted.
- A Story takes no caption: the card is the whole message.

## Configuration

| Setting | Where | Notes |
|---|---|---|
| `INSTAGRAM_POSTING_ENABLED` | `instagram.enabled` in values | Off by default |
| `INSTAGRAM_POSTER_USER_IDS` | `instagram.posterUserIds` in values | Comma-separated `user_profiles` ids |
| `INSTAGRAM_ACCESS_TOKEN` | secret `instagram-access-token` | ESO from `missing-table-app-secrets#instagram_access_token` |
| `INSTAGRAM_USER_ID` | secret `instagram-user-id` | ESO from `missing-table-app-secrets#instagram_user_id` |
| `PUBLIC_API_BASE_URL` | optional env | Host Meta fetches from; defaults to `APP_BASE_URL` |

The source of truth for the token is 1Password, `op://agents/mt-instagram`.

## The Meta app

- App **MissingTable Poster**: Business type, Development mode, Unified login,
  in the `missingtable.com` business portfolio. `@getmissingtable` is an
  Instagram Tester on it.
- The token is a **system-user token that does not expire** (`debug_token`:
  `expires_at=0`). No refresh job. A revoked token shows up as an
  `mt.instagram_failed` alert.
- It is Facebook-issued (`EAA…`), so the host is `graph.facebook.com`, not
  `graph.instagram.com`.
- Publishing cap: **100 posts per rolling 24 hours** (`content_publishing_limit`,
  checked 2026-12-05). The client checks it before each post.

Check the token without printing it:

```bash
TOK=$(op read op://agents/mt-instagram/access_token)
AID=$(op read op://agents/mt-instagram/app_id); SEC=$(op read op://agents/mt-instagram/app_secret)
curl -s -G https://graph.facebook.com/v21.0/debug_token \
  --data-urlencode "input_token=$TOK" --data-urlencode "access_token=$AID|$SEC" -o /tmp/dbg.json
jq '.data | {type, is_valid, expires_at, scopes}' /tmp/dbg.json; rm /tmp/dbg.json
```
