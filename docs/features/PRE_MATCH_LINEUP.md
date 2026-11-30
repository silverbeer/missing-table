# Pre-Match Starting Lineup

## Overview

Admins, club managers, and team managers can set starting lineups for **scheduled** matches before they go live. Lineups set pre-match automatically carry over when the match transitions to live status (same database row).

## How It Works

1. Open a **scheduled** match
2. Pick the **Lineups** tab, beside Scouting and Recent Form (SB-1915)
3. Select the home or away team
4. Choose a formation and assign players from the team roster
5. Click **"Save Lineup"** to persist

## Permissions (SB-1915)

| Role | Sees the Lineups tab | Can edit |
|------|----------------------|----------|
| Admin | Always | Both teams |
| Club Manager | When managing either team | Their club's teams only |
| Team Manager | When managing either team | Their own team only |
| Everyone else signed in | Only once a lineup is set for either team | No: a read-only pitch (`match/LineupPitch.vue`) |

Most matches have no lineup, so most viewers never see the tab. A manager sees
both teams: the one they manage in the editor, the other read-only.

The save endpoint enforces the same rule: `PUT /api/matches/{id}/lineup/{team}`
runs `ensure_can_manage_team` (the SB-1802 rule) after the role check. Before
SB-1915 it checked the role only, so any club or team manager could overwrite
any team's lineup. A service account with `manage_matches` keeps its access.

## Architecture

### Shared Composable

The `useMatchLineup.js` composable provides shared roster/lineup logic used by both:
- **`MatchDetailView.vue`** - Pre-match lineup (scheduled matches), in `MatchPreview`'s Lineups tab via its `lineup` slot
- **`useLiveMatch.js`** - Live match lineup management

This avoids code duplication and ensures both paths use the same API calls.

### Component Reuse

The existing `LineupManager.vue` component (from the live match feature) is reused directly. It is already decoupled from live match logic and accepts props for roster, lineup data, and save callbacks.

### API Endpoints Used

- `GET /api/teams/{team_id}/roster?season_id={id}` - Fetch team roster
- `GET /api/matches/{match_id}/lineup/{team_id}` - Fetch existing lineup
- `PUT /api/matches/{match_id}/lineup/{team_id}` - Save/update lineup

These endpoints work for any match status. Reading a lineup needs a sign-in
only; saving one is scoped as above.

## Files

| File | Role |
|------|------|
| `frontend/src/composables/useMatchLineup.js` | Shared roster/lineup composable |
| `frontend/src/composables/useLiveMatch.js` | Delegates to useMatchLineup |
| `frontend/src/components/MatchDetailView.vue` | Pre-match lineup UI |
| `frontend/src/components/live/LineupManager.vue` | Reusable lineup editor |
| `frontend/src/components/match/LineupPitch.vue` | Read-only lineup on the pitch (SB-1915) |
| `frontend/src/components/MatchPreview.vue` | Hosts the Lineups tab (`lineupTab` prop, `lineup` slot) |
