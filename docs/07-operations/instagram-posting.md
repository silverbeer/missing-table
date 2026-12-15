# Instagram posting (SB-2017, SB-2018, SB-2035, SB-2038, SB-2082, SB-2088)

When the owner **live scores** a match, `@getmissingtable` follows along:

| Moment | Where | Card |
|---|---|---|
| Kickoff | Story, if switched on for the match | `fest` (1080x1920), preview mode: the matchup |
| Each goal | Story, 45 s after the tap | `fest`, result mode: the score so far |
| Half-time | Story | `fest`, result mode |
| End of match | Feed post with caption, **after the scorer previews it** (SB-2038) | `fest-post`, else `stadium` |

Stories are Fest-only: a match the `fest` card will not draw (422) gets no
Stories, quietly. The final feed post works for any competition. Nothing else
posts: not scraped results, not admin edits, not another scorer's match.

## How it works

**Every feed post is previewed first (SB-2038).** Ending the match publishes
nothing. The scorer's screen opens a preview sheet (`InstagramFinalSheet.vue`):
the card exactly as it will post (`/api/matches/{id}/share-card`, same
templates in the same order), the caption, and the resolver's hashtags in an
editable box. Nothing goes out until they tap **Post**. Closing the sheet
leaves a "Preview Instagram post" button on the finished match until it is
posted. Live Stories stay automatic: they carry no caption and need the
per-match switch.

```
end_match (live clock, by a listed scorer)          [preview sheet opens]
  GET  /api/matches/{id}/live/instagram-final   caption, suggested hashtags,
                                                mentions (only when on), templates
  POST /api/matches/{id}/live/instagram-final   {hashtags: [...]}, the scorer's edit
  → notifications/instagram_posts.publish_final (the scorer waits on it)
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
only what was parked, and the link is dead after an hour. A reel's video is
parked the same way and served from `GET /api/share-cards/public/{key}.mp4`
(SB-2179).

The caption reuses the Fest feed's title and details (`ops_events.py`), plus
`INSTAGRAM_CAPTION_SUFFIX` (default: "Scores, tables and brackets at
missingtable.com"), then a blank line and the match's tags (below).

### Caption hashtags and @mentions (SB-2037)

Clubs, teams and tournaments carry an optional `instagram_handle`, and those
three plus leagues carry optional `instagram_hashtags`. One resolver,
`backend/services/instagram_tags.py`, turns a match into its tags:

- **Hashtags (on):** tournament → each side's league → each side's club → each
  side's team → `#missingtable`, duplicates dropped case-insensitively, at most
  8 in all (`#missingtable` always kept). Meta's Graph API reference
  (`ig-user/media`, `caption`) allows 30 hashtags and 20 @ tags per caption;
  8 is our choice, not theirs. A team's hashtags **add** to its club's. They
  are a suggestion: the scorer edits them in the preview sheet (up to 30)
  before posting, and the edited list is what posts.
- **@mentions (built, off):** the tournament's handle, then each side's. A
  team's handle **replaces** its club's and falls back to it when blank. They
  go in the caption only when `INSTAGRAM_MENTIONS_ENABLED` is on — a mention
  notifies the account, a hashtag notifies nobody. Off, handles are stored and
  editable in admin and never written into a caption.
- **Collab posts: never automatic.** Nothing here adds `collaborators`. A collab
  needs the other account to accept, so it is only ever a per-post choice (the
  ig-post skill, SB-2036).
- **Players are minors:** the resolver reads `clubs`, `teams`, `tournaments` and
  `leagues` by explicit column list, never `user_profiles`, so a player's
  `instagram_handle` can never reach a caption (tested).
- **Stories take no caption**, so they carry neither.
- A tag lookup that fails posts the card without tags rather than not at all.

Setting them (admin only — a wrong handle tags a stranger): the **Instagram**
box in each Admin → Clubs / Teams / Tournaments / Leagues edit dialog, or

```bash
mt club set-instagram IFA --handle ifanewengland --hashtags ifanewengland
mt team set-instagram 123 --hashtags ifau15        # added to the club's
mt tournament set-instagram 9 --hashtags mlsnextfest
mt league set-instagram Homegrown --hashtags mlsnext
mt club set-instagram IFA                          # no options: show them
mt club set-instagram IFA --handle ''              # '' clears
```

Both write `PATCH /api/admin/{clubs|teams|tournaments|leagues}/{id}/instagram`,
which changes only those two columns. Seeded by the migration: IFA →
`#ifanewengland`, MLS NEXT Fest → `#mlsnextfest`.

A failed final post releases the claim and tells the scorer why in the sheet
(409 already posted, 422 bad hashtag, 429 daily limit, 502/503 could not post);
they tap Post again. A failed Story releases its claim and posts
`mt.instagram_failed` to Slack `#mt-admin-new-users` (sb-notify). It is not
retried: the moment has passed.

### Stories (SB-2018)

**Off for every match until the scorer turns them on** (SB-2021). The live
scoring screen shows a "Post Instagram Stories" switch, on web and android,
only to a scorer in `INSTAGRAM_POSTER_USER_IDS`. Turn it on before kickoff to
get the kickoff Story.

- `PUT /api/matches/{id}/live/instagram-stories` `{"enabled": bool}` returns
  `{"available", "enabled"}`; 403 for anyone else, 503 without Redis.
- `GET /api/matches/{id}/live` carries `instagram_stories: {available, enabled}`.
- The switch is a Redis key, `mt:instagram:stories:{match_id}` (3-day TTL).
  A lost key means no Stories. The final feed post does not depend on it.
- Turning it off during a goal's 45 s wait cancels that Story.

- Claimed once per moment: `mt:instagram:posted:{match_id}:story:kickoff`,
  `…:halftime`, `…:goal:{event_id}`. Each goal posts once.
- **Undo protection.** A goal Story waits `GOAL_STORY_DELAY_SECONDS` (45 s),
  then posts only if the goal event is not soft-deleted. A mis-tap undone in
  that window never reaches Instagram. A goal undone later stays posted.
- **Quota reserve.** Stories stop when 10 or fewer of the 100 daily posts are
  left (`STORY_QUOTA_RESERVE`), so final-score posts still go out. Hitting the
  reserve is logged (`story_quota_reserve`), not alerted.
- A Story takes no caption: the card is the whole message.
- **Who scored (SB-2097).** Goal and half-time Stories use the `fest` card's
  result layout: the score in place of VS and each side's goals (minute and
  scorer, at most four, then "+N more"). A goal Story also names that goal:
  `Goal · <team> · <minute>`, the scorer and "Assist: …", each only when it
  was recorded. The backend passes the goal's event id to the renderer
  (`goal`), and the render page takes it as `?goal=`. The final post's
  `fest-post` card lists the scorers per side; `stadium` already did.

## Configuration

| Setting | Where | Notes |
|---|---|---|
| `INSTAGRAM_POSTING_ENABLED` | `instagram.enabled` in values | Off by default |
| `INSTAGRAM_POSTER_USER_IDS` | `instagram.posterUserIds` in values | Comma-separated `user_profiles` ids |
| `INSTAGRAM_ACCESS_TOKEN` | secret `instagram-access-token` | ESO from `missing-table-app-secrets#instagram_access_token` |
| `INSTAGRAM_USER_ID` | secret `instagram-user-id` | ESO from `missing-table-app-secrets#instagram_user_id` |
| `INSTAGRAM_MENTIONS_ENABLED` | `instagram.mentionsEnabled` in values | Caption @mentions; off by default (SB-2037). Hashtags need no switch |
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

## A club's or team's Fest day, posted by hand (SB-2019)

An admin posts a day from the Fest tournament page. Nothing posts on its own.

- **Where:** for a **club's day**, inside the **Share day** modal on the Club
  Day view (SB-2085), like the Match of the Day: pick the **Story** card
  (beside the two 4:5 post designs) and an admin sees **Post to Instagram
  Story** under Copy and Download. It asks first, then posts exactly that card
  (`templates: ["club-day-story"]`), and shows "Posted to the Story at …". A
  day can be posted again later as its record changes (the 10-minute repeat
  guard still applies). `components/ClubDayStoryPost.vue`. For a **team**,
  the "Post to Instagram" button in the team view (pick a team) is unchanged.
  Android: SB-2023, moving into its share screen in SB-2086.
- **What posts:**

  | Pick | Stories, in order |
  |---|---|
  | A club, on a day | `club-day-story`: the Club Day card (SB-1953) at 9:16 |
  | A team, at an age group | `fest-schedule-story`, then `fest-conference-story`: the team's Fest schedule, then its league's conference table at that age (SB-1971), its own conference lit |

  A team in no HG/AD conference posts its schedule alone. When a pick has
  more than one Story, the confirm sheet has a checkbox per Story, all ticked
  (SB-2031), so the conference table can be left out. The sheet also names
  what is posting: "IFA U19 · HG" for a team, "IFA · Sat Dec 5" for a club.
- **Preview (SB-2039):** the sheet draws every Story beside its checkbox,
  through `/api/matches/{anchor}/share-card` with the same template and side
  the post uses (`utils/cardPreview.js`, shared with the final-score sheet).
  **Post** stays disabled until every ticked Story has drawn. A Story the page
  will not draw (a team in no conference: 422) shows as skipped and is
  unticked. One that failed to draw offers "Try again". Stories take no
  caption, so there are no hashtags here.
- **Who:** admins only (`instagram_posts.can_post_club_day`), and only while
  Instagram posting is configured. Club managers later: one condition there.
- **How the cards are drawn:** as the person posting, through the same
  match-keyed renderer request as every card. The backend picks one of the
  day's matches and its side as the key (`pick_anchor`); the render page's
  `RenderDayCard.vue` reads the club, day or team from it. Test matches are
  never picked.
- **API:**
  - `GET /api/tournaments/{id}/instagram-day?club_id=&date=` or
    `?team_id=&age_group_id=` returns `{available, subject, stories,
    last_posted_at, anchor}`. `subject` is the sheet's name line, or null;
    `anchor` (`{match_id, side}`) is what the previews are drawn from.
    `available` is false for anyone else, or when there is nothing to post.
  - `POST` the same path with `{club_id, date}` or `{team_id, age_group_id}`,
    plus an optional `templates` list (a subset of GET's `stories`; absent
    posts them all), returns `{posted, incomplete}`. Errors: 400 an empty or
    unknown `templates`, 403 not allowed, 404 nothing to post (or only the
    table chosen and the team has none), 409 the same choice for the same day
    within 10 minutes, 429 the Story reserve reached,
    502 drawing or Meta failed, 503 Instagram or Redis unavailable.
  - `incomplete` means a later Story failed after an earlier one posted. The
    posted one stays up.
- Errors go back to the person posting, not to the admin Slack channel.

## Any share card, posted from the modal (SB-2106)

On web, **every** card in the share modal has a **Post to Instagram Story**
button under Copy / Download: Fest Story, Fest Photo, Fest Post, Schedule
Post / Story, Match of the Day, Stadium, Tournament Round, Team's Path, and
the rest. Nothing posts on its own.

- **What posts:** the PNG the modal draws for Download (`captureBlob`,
  html2canvas), so a photo card, the team picked for a team card and the card
  colours post exactly as previewed. The server draws nothing.
- **Shape:** a 9:16 card fills the Story. A square or 4:5 post card is fitted
  inside a 1080x1920 Story and centred on the Fest dusk (`#1c1226`), never
  cropped (`story_canvas`).
- **Who:** admins only, while Instagram posting is configured. Any match but
  a test match, in any competition.
- **Repeats:** each card can post again later (a score moves); the same card
  within 10 minutes is refused (409, `mt:instagram:image-story-recent:{match}:{card}`).
  `mt:instagram:image-story-last:...` holds when it last posted (60 days).
- **Limits:** PNG or JPEG, at most 10 MiB and 4096 px a side; anything else
  is 400.
- **API:**
  - `GET /api/matches/{id}/instagram-story/image?template=` returns
    `{available, posted_at}`.
  - `POST` the same path, multipart: `file` (the PNG) and `template` (the
    card's name, used only for the repeat guard and logs). Returns
    `{media_id, posted_at}`. Errors: 400, 403, 404 (no such match, or a test
    match), 409, 429, 502/503.
- **Android** still uses the server-drawn endpoints (SB-2099, SB-2082): it
  has no photo cards.
- **Code:** `notifications/instagram_posts.post_image_story`,
  `components/InstagramStoryPost.vue`.

## Any Fest match's preview or result, posted by hand (SB-2099)

An admin posts the Fest Story card (`fest`, 1080x1920) of **any** MLS NEXT
Fest match to the Story, in the share modal's mode: **Preview** (the matchup)
or **Result** (the score). Nothing posts on its own; it is independent of the
live-scoring Stories switch.

- **Where:** Android: the match screen's share sheet (SB-2100). The web
  share modal used this until SB-2106; it now posts the card it draws (see
  "Any share card, posted from the modal" below).
- **Who:** admins only, while Instagram posting is configured
  (`can_post_club_day`).
- **Which matches:** a match whose tournament name contains "MLS NEXT Fest"
  (`instagram_posts.is_fest_match`, mirroring `utils/festCard.js`), never a
  test match. **Result needs a score**: absent is not 0-0, so a match with no
  score has no Result button.
- **No photo.** Drawn server-side without one; the button is disabled while a
  photo is on the card.
- **Again, but not twice in a row.** A result is posted again as the score
  moves, so a mode can post more than once; the same mode within 10 minutes
  is refused (409, `mt:instagram:match-story-recent:{match_id}:{mode}`).
  `mt:instagram:match-story-last:{match_id}:{mode}` holds when it last posted
  (60 days), and the modal says so.
- **Quota:** like every Story, it stops when 10 or fewer of the 100 daily
  posts are left (`STORY_QUOTA_RESERVE`).
- **API:**
  - `GET /api/matches/{id}/instagram-story?mode=preview|result` returns
    `{available, posted_at}`. `available` is false for anyone who may not
    post, a non-Fest or test match, and `result` with no score.
  - `POST` the same path with `{"mode": "preview"|"result"}` returns
    `{media_id, posted_at}`. Errors: 403 not allowed, 404 no Fest Story card
    for this match (or no score for a result), 409 same mode within 10
    minutes, 422 a bad mode, 429 near the daily limit, 502/503 could not post.
- **Code:** `notifications/instagram_posts.post_match_story`.

## A conference's Fest day, posted by hand (SB-2102)

An admin posts every match of one **age group + stage + conference** on one
**day** to the Story, e.g. "U15 · Showcase · Northeast HG · Sat Dec 5": the
**schedule** before play, the **results** later. Nothing posts on its own.

- **Where:** web, the Fest page in day view. Once an age group, a stage and a
  conference are all chosen, a **Post to Instagram** button sits on the day
  heading. It opens a sheet with a Schedule / Results toggle and a preview
  of the card exactly as it will post. Android: SB-2104, same API.
- **Who:** admins only, while Instagram posting is configured
  (`can_post_club_day`).
- **The card:** `fest-conference-day-story` (1080x1920), drawn by
  `RenderDayCard.vue` with `IgFestConferenceDay.vue`. Rows in kickoff order:
  time, home vs away, the score once there is one (a match with no score
  shows VS, never 0-0). The conference's own teams are lit. Past 10 rows it
  shows 9 and "+N more". A results card says how many matches were played
  ("7 of 9 matches played").
- **How it is keyed:** like every card, by a match and a side. The backend
  picks a match of the day whose side team is placed in the conference
  (`conference_day_anchor`); the render page reads the conference and league
  from that side (`{side}_team_conference_ids`, `{side}_team_league` on the
  team's matches), and the age group, stage and day from the match. The
  matches list now carries `home_team_conference_ids` /
  `away_team_conference_ids` whenever it is filtered by team or conference.
- **Results need a score.** Before any match of the day has one, Results is
  not offered (GET `available` false; POST 404).
- **Again, but not twice in a row.** Each mode can post again (results come
  in through the day); the same choice within 10 minutes is refused (409,
  `mt:instagram:conf-day-recent:...`). `mt:instagram:conf-day-last:...`
  holds when each mode last posted (30 days).
- **API:**
  - `GET /api/tournaments/{id}/instagram-conference-day?age_group_id=&stage=&conference_id=&date=&mode=schedule|results`
    returns `{available, subject, last_posted_at, anchor}`; preview the card
    through `/api/matches/{anchor.match_id}/share-card?template=fest-conference-day-story&side=&mode=preview|result`.
  - `POST` the same path with `{age_group_id, stage, conference_id, date, mode}`
    returns `{media_id, posted_at}`. Errors: 400 bad date, 403 not allowed,
    404 nothing to post (or no results yet), 409 same choice within 10
    minutes, 422 bad mode, 429 near the daily limit, 502/503 could not post.
- **Code:** `notifications/instagram_posts.post_conference_day`,
  `components/ConferenceDayPost.vue`, `utils/festConferenceDay.js`.

## A conference's cross-conference table, posted by hand (SB-2103)

From the Fest **Conference** view, an admin posts the conference-vs-
conference table (SB-1971) to the Story with one conference lit: how strong
and deep that conference is at Fest. Nothing posts on its own.

- **Where:** web, under the table on the Conference view: **Post to
  Instagram**. The sheet picks the conference to light (the match list's
  chosen conference first, else the viewer's own), previews the card, and
  posts. Android: SB-2104, same API.
- **Which table:** the page's own filter. One age group posts
  `fest-conference-story` (the team-day table card, SB-2019); **All ages**
  posts `fest-conference-all-story`, the league's table across every age
  group, titled "All ages HG Conferences". Homegrown and Academy only: the
  Pro Player Pathway has no Story card.
- **The card (SB-2112):** columns MP W D L GD PTS **PPM** (points per match; the API field is `ppg`). The table is
  ranked by points per match (then PTS, GD, GF), so PPM is the big last
  column and the card says "Ranked by points per match": a conference that
  played more can have more points and still sit lower. No counted match
  shows "—", never 0.00.
- **As of a day (SB-2112):** the sheet's **Table as of** picks "Now" (every
  result so far) or a day with results, e.g. "After Day 1 · Sat Dec 5" to
  post the table after Day 1 while Day 2 is under way. Later matches leave
  the table and its coverage line alike. When a day is picked, the card says
  so ("After Day 1 · Sat Dec 5"); "Now" carries no such line. Days count
  per age group from its first main-event day (SB-2115): U15 at 2026 Fest
  played the GA Cup qualifier Dec 8-9 and its main event from Dec 10, so Dec
  10 is Day 1 and the qualifier days show as dates ("After Tue Dec 8"). The
  all-ages table always shows dates.
  The days come from the standings' `result_days`.
- **How it is keyed:** an anchor match whose side team is placed in the
  conference (at the age group, when there is one). The one-age card lights
  the side team's conference; the all-ages card reads the conference from
  that side (`{side}_team_conference_ids`) and lights it
  (`conferenceCard(..., { conferenceId })`).
- **Who / repeats / quota:** admins only; the same table (conference + age
  group + day it stands after) within 10 minutes is 409; `mt:instagram:conf-table-last:...` holds
  when it last posted (30 days); the Story quota reserve applies.
- **API:**
  - `GET /api/tournaments/{id}/instagram-conference-table?conference_id=&age_group_id=&through=`
    (no `age_group_id`: all ages; no `through`: now) returns `{available,
    subject, template, last_posted_at, anchor, through}`; preview through
    `/api/matches/{anchor.match_id}/share-card?template={template}&side=&through=`.
  - `POST` the same path with `{conference_id, age_group_id?, through?}`
    returns `{media_id, posted_at}`. Errors: 400 `through` is not
    YYYY-MM-DD, 403, 404 the conference has no match here, 409, 429,
    502/503.
  - `GET /api/tournaments/{id}/conference-standings` takes the same
    optional `through`, and returns `through` and `result_days`.
  - The card renderer's `/render` takes `through` and passes it to
    `/render/card?through=`.
- **Code:** `notifications/instagram_posts.post_conference_table`,
  `components/ConferenceTablePost.vue`.

## The Match of the Day, posted by hand (SB-2082)

An admin posts a tournament's Match of the Day card to the Story from the
share modal. Nothing posts on its own.

- **Where:** Android, the share sheet with the **Match of the Day** card
  (`fest-motd`, 9:16) chosen (SB-2083); the backend draws the same template
  through the card-renderer, as the admin. The web share modal now posts
  the card it draws instead (SB-2106, below).
- **Who:** admins only, while Instagram posting is configured
  (`can_post_club_day`, the same rule as a day). Everyone else sees no button.
- **No photo.** The Story is drawn server-side without one, so the button is
  disabled while a photo is on the card. Reopen the modal to post it without.
- **Once per match.** `mt:instagram:posted:{match_id}:story:motd` holds when it
  posted (60 days); the modal then says "Posted to the Story at …". A failed
  post releases it.
- **Quota:** like every Story, it stops when 10 or fewer of the 100 daily
  posts are left (`STORY_QUOTA_RESERVE`).
- **API:**
  - `GET /api/matches/{id}/instagram-motd-story` returns `{available,
    posted_at}`. `available` is false for anyone who may not post, for a
    match that is not one of its tournament's Matches of the Day that day
    (any age group or stage), and for a test match.
  - `POST` the same path returns `{media_id, posted_at}`. Errors: 403 not
    allowed, 404 not a Match of the Day (or the renderer would not draw it),
    409 already posted, 429 near the daily limit, 502/503 could not post.
- **Code:** `notifications/instagram_posts.post_motd_story`.

## A knockout bracket, shared or posted by hand (SB-2088)

The Bracket view of a large tournament (Fest) has a **Share** button beside
the bracket chips. It opens one modal for the bracket on screen (age group +
bracket, e.g. "U16 · GA Cup Qualifier Bracket C"), like Club Day.

- **The card** (`components/ig/IgBracket.vue`, built by `bracketCard` in
  `utils/bracketLayout.js`): Fest dusk colours, the bracket's name as the
  hero, then its rounds stacked Round of 16 → Final, two matches a row in
  bracket order. A result shows its score (winner's in gold, loser dimmed);
  a match not played shows no score, never 0; a match not drawn yet is a
  dashed **TBD** box. A round whose matches share a day carries the date in
  its header. At most four rounds: a 32-team bracket starts at the Round of
  16 on the card (the page still shows all five). Once the final has a
  winner the Story names the champion.
- **Same placement as the page.** `placeBracket` (explicit
  `tournament_round_order`, then feeder, then id order) is shared by
  `TournamentBracket.vue` and the card, so they never disagree.
- **Everyone logged in:** Story (1080×1920) or Post (1080×1350), Copy to
  clipboard or Download PNG.
- **Admin, Story chosen:** **Post to Instagram Story** → confirm → posts.
  Admins only, while Instagram posting is configured (`can_post_club_day`).
  A bracket can be posted again as results come in; the same bracket twice
  within 10 minutes is refused. `components/BracketStoryPost.vue`.
- **How it is drawn:** server-side, as the admin, through the card-renderer
  with template `bracket-story`, keyed by one match of the bracket
  (`bracket_anchor`: a bracket-round match, never a test match). The render
  page (`RenderDayCard.vue`) reads the bracket from that match's tournament,
  age group and `tournament_group`.
- **API:**
  - `GET /api/tournaments/{id}/instagram-bracket?age_group_id=&group=`
    returns `{available, subject, last_posted_at, anchor}`. `available` is
    false for anyone who may not post and for a bracket with no matches.
    400 without both parameters.
  - `POST` the same path with `{age_group_id, group}` returns `{media_id,
    posted_at}`. Errors: 403 not allowed, 404 no matches, 409 posted in the
    last 10 minutes, 429 the Story reserve reached, 502 drawing or Meta
    failed, 503 Instagram or Redis unavailable.
  - Redis: `mt:instagram:bracket-recent:{tournament}:{age}:{group}` (10 min
    guard), `mt:instagram:bracket-last:…` (when it last posted, 30 days).
- **Android:** SB-2089.


## A carousel from supplied slides (SB-2035)

Marketing posts — a feature launch, a recap — are not about a match, so they
come in as files: 2-10 slides and a caption, sent by an admin.

```bash
mt --env prod ig post-carousel s1.jpg s2.jpg s3.jpg s4.jpg --caption-file caption.txt
#   OK 4 slides, 1080x1350, caption 812 chars
#   fingerprint: 3f9c1a0b7d2e4c55
mt --env prod ig post-carousel s1.jpg s2.jpg s3.jpg s4.jpg --caption-file caption.txt --go 3f9c1a0b7d2e4c55
#   Posted media 1790...
#   https://www.instagram.com/p/...
```

`POST /api/admin/instagram/carousel` (multipart: `files` repeated, `caption`,
`dry_run`, `fingerprint`), admin only.

- **A dry run is the default.** It checks every slide and the caption and
  publishes nothing. Problems come back together, by slide: `slide 3: 1080x1080
  does not match slide 1's shape (1080x1350)`.
- **Slides**: JPEG or PNG (PNG is flattened to JPEG), at most 8 MB, all one
  shape, between 4:5 portrait and 1.91:1 landscape. Instagram crops every slide
  to the first one's shape, so mixed shapes are refused rather than cropped.
- **Caption**: at most 2,200 characters, 30 hashtags, 20 @mentions. Hashtags
  go in the caption; carousel items carry none.
- **The fingerprint is the preview.** It is a hash of every slide's bytes, in
  order, and the caption. A real post must send the fingerprint its dry run
  returned, so only what was previewed can go out; change a slide, the order or
  a word of the caption and the post is refused (409) until a new dry run.
- The same carousel twice within 24 hours is refused (409). A failed publish
  releases that lock so it can be retried.
- Each slide is parked behind the one-hour public link
  (`/api/share-cards/public/{key}.jpg`) for Meta to fetch, as the match cards
  are. A carousel counts as one post against the daily cap.
- Meta's error message is passed back on a 502 (it names the problem, never the
  token).

The `ig-post` Claude skill (`.claude/skills/ig-post/`, SB-2036) drives this from a
session: draft the slides as HTML, render them to JPEG, open an Instagram-style
preview (`scripts/preview.py`: swipeable slides, folded caption, hashtags, the
exact files), and publish only on an explicit "Go".


## A reel from a photo sequence (SB-2179)

The carousel's sibling: 2-10 photos become one short video and post as a
Reel. `mt` stitches the photos into an MP4 with **FFmpeg on the admin's
machine** — the server never runs FFmpeg — then sends the video through the
same dry-run-then-`--go` flow.

```bash
mt --env prod ig post-reel p1.jpg p2.jpg p3.jpg --caption-file caption.txt [--seconds 3] [--out reel.mp4]
#   OK 3 photos, 1080x1350, 9s, 861 KB, caption 812 chars
#   video: /var/folders/.../mt-reel-abc/reel.mp4      ← watch it before you say go
#   fingerprint: c7e8f593c4694bad
mt --env prod ig post-reel p1.jpg p2.jpg p3.jpg --caption-file caption.txt --go c7e8f593c4694bad
#   Posted media 1790...
#   https://www.instagram.com/reel/...
```

`POST /api/admin/instagram/reel` (multipart: `file`, `caption`, `dry_run`,
`fingerprint`), admin only. Errors as the carousel: 400 a bad video or
caption, 403 not an admin, 409 not what was previewed or already posted in 24
hours, 429 near the daily cap, 502 Meta refused (its message is passed back),
503 not configured or Redis down.

- **FFmpeg must be on PATH** (`brew install ffmpeg`); without it `mt` stops
  before calling the API and says so.
- **Photos**: JPEG or PNG, at most 8 MB each, all one shape (a reel does not
  crop, so a mismatched photo would get bars). The video takes the first
  photo's shape, at most 1080 wide, sides even. Meta recommends 9:16 for the
  Reels tab; other shapes show with bars there.
- **The video**: H.264 High, yuv420p, closed GOP, 30 fps, `--seconds` per photo
  (default 3, 1-10; at least 3 s in all, Meta's minimum), a silent AAC track
  (Meta's spec does not say an audio track is optional), moov atom first
  (`+faststart`). Meta's Reel spec: MP4/MOV, H.264 or HEVC, 23-60 fps,
  3 s - 15 min, width at most 1920.
- **The fingerprint is the video's bytes and the caption.** `mt` encodes
  bit-exactly (no metadata, `+bitexact`), so `--go` rebuilds the same bytes
  from the same photos, order, `--seconds` and FFmpeg build, and the server
  matches its dry run. Change any of those — upgrading FFmpeg in between
  included — and the post is refused (409) until a new dry run.
- The server checks the container only (MP4, moov before mdat, at most 20 MB);
  codec and duration are `mt`'s settings, and Meta has the last word when it
  processes the video.
- **A real post waits for Meta to process the video**: up to 5 minutes, polled
  every 10 s (Meta suggests once a minute for at most 5). The CLI allows that
  request 6 minutes, and the route has its own Ingress
  (`<release>-reel-upload`, `ingress.reelUpload` in values) with a 25m body and
  a 360 s read timeout. Every other route keeps nginx's defaults (1m, 60 s).
- `share_to_feed` is on: the reel shows on the profile grid as well as the
  Reels tab.
