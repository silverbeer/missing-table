# Authentication Architecture Refactor: Client-Side to Backend-Centered

## Executive Summary

This document outlines the implementation plan to refactor the Missing Table authentication system from client-side Supabase authentication to a backend-centered approach. This change will resolve Kubernetes networking issues, improve security, and create a more maintainable architecture.

> **Update (2025-11-28):** Backend security monitoring hooks referenced later in this doc were removed from the codebase. Treat those sections as legacy notes only.

## Table of Contents

1. [Current State Analysis](#current-state-analysis)
2. [Target Architecture](#target-architecture)
3. [Implementation Phases](#implementation-phases)
4. [Detailed Code Changes](#detailed-code-changes)
5. [Kubernetes Configuration](#kubernetes-configuration)
6. [Migration Strategy](#migration-strategy)
7. [Testing and Validation](#testing-and-validation)
8. [Benefits and Trade-offs](#benefits-and-trade-offs)

## Current State Analysis

### Current Architecture Problems

#### 1. **Networking Issues**
```
Frontend Pod (k8s) → [FAILS] → Supabase (127.0.0.1:55321)
Frontend Pod (k8s) → [FAILS] → Backend Pod (192.168.5.15:8000 LoadBalancer)
```

**Issues:**
- Frontend pods cannot reach `127.0.0.1:55321` (localhost from k8s pod perspective)
- LoadBalancer IP `192.168.5.15:8000` is not accessible in current setup
- Port-forwarding works for testing but not for production deployment

#### 2. **Current Authentication Flow**
```javascript
// Frontend stores/auth.js - CURRENT PROBLEMATIC APPROACH
const { data, error } = await supabase.auth.signInWithPassword({
  email,
  password,
});

// Direct client-side Supabase calls:
supabase.auth.signUp()           // ❌ Network fails in k8s
supabase.auth.signInWithPassword() // ❌ Network fails in k8s  
supabase.auth.signOut()          // ❌ Network fails in k8s
supabase.from('user_profiles')   // ❌ Network fails in k8s
```

#### 3. **Security Concerns**
- Supabase anon key exposed in frontend environment variables
- Direct database access from browser
- Auth state management scattered across frontend components

### Current Backend Implementation Status

**✅ Good News: Backend auth infrastructure already exists!**

```python
# backend/app.py - EXISTING ENDPOINTS
@app.post("/api/auth/signup")     # ✅ Already implemented
@app.post("/api/auth/login")      # ✅ Already implemented
@app.post("/api/auth/logout")     # ✅ Already implemented
@app.get("/api/auth/profile")     # ✅ Already implemented

# backend/auth.py - EXISTING AUTH MANAGER
class AuthManager:                # ✅ Already implemented
    def verify_token()            # ✅ JWT verification working
    def get_current_user()        # ✅ FastAPI dependency ready
    def require_role()            # ✅ Authorization working
```

## Target Architecture

### New Authentication Flow
```
Frontend Pod (k8s) → [k8s service] → Backend Pod → Supabase (external)
```

**Benefits:**
- ✅ Simple k8s internal networking
- ✅ All external connections handled by backend
- ✅ Centralized auth logic
- ✅ Better security and monitoring

### API Design

#### 1. **Authentication Endpoints**
```
POST /api/auth/login
POST /api/auth/signup  
POST /api/auth/logout
POST /api/auth/refresh
GET  /api/auth/me
PUT  /api/auth/profile
```

#### 2. **Session Management**
- Backend handles all Supabase JWT tokens
- Frontend receives simplified session tokens
- Automatic token refresh handled by backend

##### Silent refresh & session lifetime (SB-78)

Goal: users on the phone PWA / laptop / desktop stay logged in for **30 days of
inactivity** without re-entering their password. The access token stays
short-lived (1h) for security; longevity comes from the **refresh token**.

How it works (frontend `stores/auth.js`):

- **`expires_at` is persisted.** `/api/auth/login` and `/api/auth/refresh` both
  return `expires_at`; `setSession` stores it in `localStorage` (`token_expires_at`)
  and decodes the JWT `exp` as a fallback. Without this, `isTokenExpiringSoon()`
  can never fire.
- **Proactive refresh timer.** A 60s interval refreshes the token once it is
  within 5 minutes of expiry, so an active session never lapses to a 401.
- **Refresh-on-resume.** `visibilitychange` + `focus` listeners refresh on tab
  resume — mobile PWAs/Safari freeze timers while backgrounded, so the interval
  alone can't cover a long suspend.
- **Single-flight guard.** Concurrent refreshes share one in-flight promise.
  With refresh-token rotation enabled, two parallel refreshes would send the
  same token twice and the second (already-rotated) send would be rejected,
  forcing a spurious logout.

**Supabase config.** Access-token TTL is `jwt_expiry = 3600` (local
`supabase/config.toml`). The 30-day idle window is the refresh-token
**inactivity timeout**. Refresh-token rotation stays enabled.

- **Local:** pinned in `supabase/config.toml` `[auth.sessions]` as
  `inactivity_timeout = "720h"` with **no `timebox`** (SB-120). A unit test
  (`backend/tests/unit/test_session_config.py`) guards against drift.
- **Production:** the same values live in the **Supabase Cloud dashboard**
  (Auth → Sessions), *not* the repo, and must be kept in sync:

  | Dashboard field | Required value | Why |
  |---|---|---|
  | `Inactivity timeout` | **30 days** (or unset) | The 30-day idle window. Anything shorter logs active users out early. |
  | `Time-box user sessions` | **unset** (or ≥ 30 days) | A time-box force-logs-out on a fixed schedule regardless of activity. |
  | `JWT expiry` | `3600` | Short-lived access token; longevity comes from the refresh token. |

> **SB-120 incident:** users were force-logged-out roughly **daily** (distinct
> from the hourly SB-115 bug). Root cause: a production session **time-box** /
> short inactivity timeout in the dashboard silently capped the 30-day intent.
> Fix = align the dashboard fields above; the repo config + test prevent the
> local side from drifting again.

##### Roster context drives personalized defaults (SB-599)

`/api/auth/me` returns a `current_teams` array built from `player_team_history`
via `player_dao.get_all_current_player_teams()`. It is the source of truth for
team membership — `user_profiles.team_id` is only set during invite-code signup,
not when a player is added through the roster manager.

Each entry carries the viewer's **current-season roster context**:

```jsonc
{
  "team_id": 19,
  "team":      { "id": 19, "name": "IFA", "club": { … } },
  "season":    { "id": 184, "name": "2026-2027" },
  "age_group": { "id": 3, "name": "U15" },        // SB-599
  "league":    { "id": 1, "name": "Homegrown" },  // SB-599
  "division":  { "id": 1, "name": "Northeast" }   // SB-599
}
```

Entries are ordered newest season first (`select_current_teams`, SB-441), so the
first one is the answer for a player on more than one team (e.g. outdoor +
futsal). It is computed for every **non-admin** role — admins browse all age
groups, so there is nothing to personalize and no reason to pay for the query.

The auth store exposes this as `currentTeam`, `userCurrentTeamId`,
`userAgeGroupId`, `userLeagueId` and `userDivisionId`. The Table and Matches
views use them to open on the viewer's own age group / league / division instead
of the app-wide **U14 + Homegrown + Northeast** fallback, and to preselect their
club and team on the My Club tab.

Two rules the views must preserve:

- **Never override a manual pick.** Each view tracks whether the viewer chose an
  age group; a profile that resolves after mount only applies when they haven't.
- **`league`/`division` come from the roster row, not the team.** Club teams are
  umbrella records spanning several age groups, so the team-level league and
  division can't answer "which one is this viewer in".

Anonymous visitors, admins, and users with no current roster row keep the U14
fallback.

##### Account preferences and the age-group precedence (SB-1286)

`user_profiles.preferences` is a jsonb object whose shape is owned by
`backend/user_preferences.py` (`UserPreferences`, `extra="forbid"`). A new
preference is a field there plus a UI control — no migration. Absent key means
"no preference"; it is never read as a zero value.

- `GET /api/auth/profile` and `/api/auth/me` return `preferences` (`{}` when unset).
- `PUT /api/auth/profile` with `{"preferences": {...}}` **merges**: keys not sent
  are kept, `null` removes a key. `default_age_group_id` must name an existing
  age group (400 otherwise). Customisation fields (`overlay_style`, colours) are
  only written when the client sends them, so a preferences-only save does not
  reset them.
- `role` and `team_id` are **admin-only** on `PUT /api/auth/profile` (403 for
  anyone else, and nothing in that request is saved). `team_id` is an
  authorization input — `can_manage_team` and `can_edit_match` grant a team
  manager whatever team their profile names, re-read on every request — so a
  self-service write would let a manager take over any team (SB-1542). Team
  changes go through the audited admin edit (`PATCH /api/admin/users/{id}`).
- The store exposes `preferredAgeGroupId` and `updatePreferences()`. The latter
  does not toggle `state.loading` — ProfileRouter swaps the page for a spinner on
  that flag.
- The UI is `PreferencesCard.vue`, rendered by ProfileRouter for every role.

Table and Matches choose their opening age group in this order
(`utils/defaultAgeGroup.js`):

0. the address — `/?age=3`, `/fixtures?age=3` (SB-2172). A link always wins
1. the remembered pick (`useFilterMemory`, SB-1112) — **last pick wins**. Kept in
   this browser and, signed in, on the account (`user_profiles.filter_memory`,
   SB-1715), so it follows the viewer to another device; the later-saved copy wins
2. `preferences.default_age_group_id`
3. the roster row's age group (above)
4. U14

Saving the preference clears both views' remembered filters, in that browser and
on the account, so the change shows on the next visit on every device. jsonb carries no foreign key, so a
preference naming a deleted age group falls through to the next rung. The roster
row's `league`/`division` are applied only when the chosen age group *is* the
roster row's; otherwise the division comes from the team's primary division
for the chosen age group (`teamDivisionFor` in `utils/teamDivisions.js`, home
league first — a team may play one age group in several divisions, SB-1468).

##### A manager role is not a team scope (SB-1802)

`require_team_manager_or_admin` checks the **role** only. Every endpoint behind
it that takes a team, player or match from the caller must also check *which*
one, or any manager can edit any team by changing an id in the URL.

- Team-scoped writes (`/api/teams/{team_id}/roster*`, `/players/age-group`,
  `/api/team-mappings`) call `ensure_can_manage_team(user, team_id)` in `app.py`
  before any read or write: admin → any team, team-manager → their own
  `team_id`, club_manager → teams in their `club_id` (none without one).
- Player writes under `/api/admin/players/*` resolve the player's current
  teams (`ensure_can_manage_player`) or the history row's team. Assigning a
  player to a team needs the target team *and*, if the player is already on a
  team, one of their current teams.
- Match writes use `can_edit_match` (either side of the match).

Denials are a generic `403 "You can only manage your own team"`.

##### Backend auth clients must be stateless (SB-115)

The backend's shared Supabase clients (`auth_ops_client`, `auth_service_client`
in `app.py`) are created with `ClientOptions(auto_refresh_token=False,
persist_session=False)`. With the library defaults, any user's login/refresh
stored their session on the shared client and supabase_auth's background thread
silently refreshed it — **rotating that user's refresh token server-side**.
The device still held the pre-rotation token, so its next refresh was rejected
as "already used" and the user was forced to log in again (on every device).
The stateless options mean: no stored session, no background refresh thread,
no cross-request session bleed. Relatedly, `/api/auth/logout` revokes the
*caller's own* JWT via `auth.admin.sign_out(jwt, "local")` instead of calling
`sign_out()` on the shared client (which revoked whatever session that client
happened to hold). The explicit `"local"` scope is load-bearing (SB-116):
supabase_auth defaults to `scope="global"`, which revokes **every** session for the
user — logging out on one device logged the user out everywhere.

#### 3. **Frontend Changes**
```javascript
// NEW APPROACH - Backend API calls
const response = await fetch('/api/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ email, password })
});
```

## Implementation Phases

### Phase 1: Backend API Enhancements ⏱️ ~4 hours

**Goal:** Ensure backend auth endpoints are complete and return frontend-friendly responses

#### 1.1 Update Login Endpoint Response
```python
# Current: Returns Supabase objects
# Target: Return clean JSON for frontend consumption

@app.post("/api/auth/login")
async def login(request: Request, user_data: UserLogin):
    # ... existing auth logic ...
    
    # NEW: Return frontend-friendly response
    return {
        "success": True,
        "user": {
            "id": response.user.id,
            "email": response.user.email,
            "profile": profile
        },
        "session": {
            "access_token": response.session.access_token,
            "refresh_token": response.session.refresh_token,
            "expires_at": response.session.expires_at
        }
    }
```

#### 1.2 Add Missing Endpoints
```python
@app.post("/api/auth/refresh")
async def refresh_token(request: Request, refresh_data: RefreshToken):
    """Refresh JWT token using refresh token"""
    
@app.get("/api/auth/me")  
async def get_current_user_profile(current_user: dict = Depends(auth_manager.get_current_user)):
    """Get current user info - for frontend auth state"""
```

#### 1.3 Update CORS and Error Handling
- Ensure all auth endpoints have proper CORS
- Standardize error response format
- Add request/response logging

### Phase 2: Frontend Authentication Refactor ⏱️ ~6 hours

**Goal:** Replace all direct Supabase calls with backend API calls

#### 2.1 Update Auth Store (`frontend/src/stores/auth.js`)

**Before:**
```javascript
const login = async (email, password) => {
  const { data, error } = await supabase.auth.signInWithPassword({
    email,
    password,
  });
  // ... handle response
};
```

**After:**
```javascript
const login = async (email, password) => {
  try {
    setLoading(true);
    clearError();

    const response = await fetch('/api/auth/login', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ email, password }),
    });

    if (!response.ok) {
      const errorData = await response.json();
      throw new Error(errorData.detail || 'Login failed');
    }

    const data = await response.json();
    
    // Store session data
    setUser(data.user);
    setSession(data.session);
    setProfile(data.user.profile);
    
    // Store tokens for API calls
    localStorage.setItem('auth_token', data.session.access_token);
    localStorage.setItem('refresh_token', data.session.refresh_token);

    return { success: true, user: data.user };
  } catch (error) {
    setError(error.message);
    return { success: false, error: error.message };
  } finally {
    setLoading(false);
  }
};
```

#### 2.2 Update All Auth Methods

| Current Supabase Method | New Backend API Call |
|------------------------|---------------------|
| `supabase.auth.signUp()` | `POST /api/auth/signup` |
| `supabase.auth.signInWithPassword()` | `POST /api/auth/login` |
| `supabase.auth.signOut()` | `POST /api/auth/logout` |
| `supabase.auth.getSession()` | `GET /api/auth/me` |
| `supabase.auth.refreshSession()` | `POST /api/auth/refresh` |
| `supabase.from('user_profiles')` | `GET /api/auth/profile` |

#### 2.3 Remove Supabase Client Dependencies
```javascript
// REMOVE these imports:
import { createClient } from '@supabase/supabase-js';
export const supabase = createClient(supabaseUrl, supabaseAnonKey);

// REMOVE environment variable dependencies:
// VUE_APP_SUPABASE_URL
// VUE_APP_SUPABASE_ANON_KEY
```

#### 2.4 Update API Client Configuration
```javascript
// frontend/src/config/api.js - UPDATE
const getApiUrl = () => {
  // Simplified - always use backend service
  if (typeof window !== 'undefined') {
    const { protocol, hostname } = window.location;
    
    // If running on localhost (development), use port-forward
    if (hostname === 'localhost' || hostname === '127.0.0.1') {
      return 'http://localhost:8000';
    }
    
    // In k8s, use internal service name
    return 'http://missing-table-backend:8000';
  }
  
  return 'http://localhost:8000';
};
```

### Phase 3: Kubernetes Configuration Simplification ⏱️ ~2 hours

**Goal:** Simplify k8s networking now that frontend only talks to backend

#### 3.1 Update Helm Values
```yaml
# helm/missing-table/values.yaml
frontend:
  env:
    nodeEnv: "development"
    # REMOVE: supabaseUrl - no longer needed
    # REMOVE: supabaseAnonKey - no longer needed
    # UPDATE: Use internal k8s service
    apiUrl: "http://missing-table-backend:8000"
    vueAppDisableSecurity: "true"
```

#### 3.2 Verify Backend Configuration
```yaml
backend:
  env:
    databaseUrl: "postgresql://postgres:postgres@host.rancher-desktop.internal:55322/postgres"
    # Backend still needs Supabase connection for auth operations
    # Keep existing backend Supabase config
```

### Phase 4: Testing and Validation ⏱️ ~3 hours

**Goal:** Ensure all auth flows work end-to-end

#### 4.1 Update Login Uptime Test
```python
# scripts/login_uptime_test.py - UPDATE
async def test_login_process(self):
    """Test the complete login process - now tests backend API"""
    try:
        # Fill form as before...
        # Click login button as before...
        
        # NEW: Wait for successful API call to backend
        # Look for success indicators after backend login
        # Verify JWT token is stored in localStorage
        
        return True
    except Exception as e:
        return False
```

#### 4.2 Create Backend Auth Test
```python
# scripts/auth_backend_test.py - NEW
def test_auth_endpoints():
    """Test all backend auth endpoints directly"""
    # Test signup
    # Test login  
    # Test profile retrieval
    # Test token refresh
    # Test logout
```

### Phase 5: Cleanup and Documentation ⏱️ ~1 hour

#### 5.1 Remove Unused Dependencies
```json
// frontend/package.json - REMOVE
"@supabase/supabase-js": "^x.x.x"
```

#### 5.2 Update Documentation
- Update CLAUDE.md with new auth flow
- Document simplified k8s deployment
- Update troubleshooting guides

## Detailed Code Changes

### Backend Changes

#### 1. Enhanced Login Endpoint
> Login logging now uses structlog context binding (see `backend/app.py`).

```

### Frontend Changes

**Ending a session removes the session, nothing else (SB-245).** Every path that
drops a login (logout, a rejected refresh token, a bad token on page load) calls
`clearStoredAuth()` in `stores/auth.js`. It removes the keys in
`AUTH_STORAGE_KEYS` plus supabase-js's `sb-*-auth-token`, and leaves the
theme, saved filters, the changelog marker and dismissed prompts alone: those
belong to the device. Never call `localStorage.clear()` or
`sessionStorage.clear()`; the latter would also drop `mt_return_path`, the
page a user returns to after logging in. A new auth key goes in
`AUTH_STORAGE_KEYS`.


#### 1. Simplified Auth Store
```javascript
// frontend/src/stores/auth.js - COMPLETE REWRITE

import { reactive, computed } from 'vue';
import { addCSRFHeader, clearCSRFToken } from '../utils/csrf';

// Remove Supabase imports entirely

// Auth store
const state = reactive({
  user: null,
  session: null,
  profile: null,
  loading: false,
  error: null,
});

export const useAuthStore = () => {
  // Computed properties (keep existing)
  const isAuthenticated = computed(() => !!state.session);
  const isAdmin = computed(() => state.profile?.role === 'admin');
  // ... other computed properties

  // Helper functions
  const setLoading = loading => {
    state.loading = loading;
  };

  const setError = error => {
    state.error = error;
  };

  const clearError = () => {
    state.error = null;
  };

  const setUser = user => {
    state.user = user;
  };

  const setSession = session => {
    state.session = session;
    if (session?.access_token) {
      localStorage.setItem('auth_token', session.access_token);
      localStorage.setItem('refresh_token', session.refresh_token);
    }
  };

  const setProfile = profile => {
    state.profile = profile;
  };

  // NEW: API call helper with auth headers
  const apiCall = async (endpoint, options = {}) => {
    const token = localStorage.getItem('auth_token');
    const defaultHeaders = {
      'Content-Type': 'application/json',
    };
    
    if (token) {
      defaultHeaders.Authorization = `Bearer ${token}`;
    }

    const response = await fetch(endpoint, {
      ...options,
      headers: {
        ...defaultHeaders,
        ...options.headers,
      },
    });

    if (response.status === 401) {
      // Token expired, try refresh
      await refreshToken();
      // Retry original request
      const retryToken = localStorage.getItem('auth_token');
      if (retryToken) {
        defaultHeaders.Authorization = `Bearer ${retryToken}`;
        return fetch(endpoint, {
          ...options,
          headers: {
            ...defaultHeaders,
            ...options.headers,
          },
        });
      }
    }

    return response;
  };

  // NEW: Auth actions using backend API
  const signup = async (email, password, displayName) => {
    try {
      setLoading(true);
      clearError();

      const response = await fetch('/api/auth/signup', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          email,
          password,
          display_name: displayName,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Signup failed');
      }

      const data = await response.json();
      return { success: true, message: data.message };

    } catch (error) {
      setError(error.message);
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  const login = async (email, password) => {
    try {
      setLoading(true);
      clearError();

      const response = await fetch('/api/auth/login', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ email, password }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Login failed');
      }

      const data = await response.json();

      setUser(data.user);
      setSession(data.session);
      setProfile(data.user.profile);

      return { success: true, user: data.user };

    } catch (error) {
      setError(error.message);
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  const logout = async () => {
    try {
      setLoading(true);
      
      const response = await apiCall('/api/auth/logout', {
        method: 'POST',
      });

      // Clear local state regardless of API response
      setUser(null);
      setSession(null);
      setProfile(null);
      localStorage.removeItem('auth_token');
      localStorage.removeItem('refresh_token');
      clearCSRFToken();

      return { success: true };

    } catch (error) {
      // Still clear local state on error
      setUser(null);
      setSession(null);  
      setProfile(null);
      clearStoredAuth(); // auth keys only (SB-245)
      setError(error.message);
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  const refreshToken = async () => {
    try {
      const refreshToken = localStorage.getItem('refresh_token');
      if (!refreshToken) {
        throw new Error('No refresh token');
      }

      const response = await fetch('/api/auth/refresh', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });

      if (!response.ok) {
        throw new Error('Token refresh failed');
      }

      const data = await response.json();
      setSession(data.session);

      return { success: true };

    } catch (error) {
      // Refresh failed, force logout
      setUser(null);
      setSession(null);
      setProfile(null);
      clearStoredAuth(); // auth keys only (SB-245)
      return { success: false, error: error.message };
    }
  };

  const initialize = async () => {
    try {
      setLoading(true);

      // Check for existing token
      const token = localStorage.getItem('auth_token');
      if (!token) {
        return;
      }

      // Get current user info from backend
      const response = await apiCall('/api/auth/me');

      if (response.ok) {
        const data = await response.json();
        setUser(data.user);
        setProfile(data.user.profile);
        setSession({ access_token: token }); // Minimal session object
      } else {
        // Invalid token, clear storage
        clearStoredAuth(); // auth keys only (SB-245)
      }

    } catch (error) {
      console.error('Auth initialization error:', error);
      clearStoredAuth(); // auth keys only (SB-245)
    } finally {
      setLoading(false);
    }
  };

  // Return public interface
  return {
    // State
    state,
    
    // Computed
    isAuthenticated,
    isAdmin,
    isTeamManager,
    canManageTeam,
    userRole,
    userTeamId,
    
    // Actions
    signup,
    login,
    logout,
    initialize,
    refreshToken,
    apiCall,
    
    // Utilities
    setLoading,
    setError,
    clearError,
  };
};
```

## Kubernetes Configuration

### Simplified Helm Configuration

```yaml
# helm/missing-table/values.yaml - UPDATED

frontend:
  env:
    nodeEnv: "development"
    # REMOVED: supabaseUrl - no longer needed
    # REMOVED: supabaseAnonKey - no longer needed
    # SIMPLIFIED: Internal k8s networking only
    apiUrl: "http://missing-table-backend:8000"
    vueAppDisableSecurity: "true"

backend:
  env:
    # Backend still needs external Supabase connection
    databaseUrl: "postgresql://postgres:postgres@host.rancher-desktop.internal:55322/postgres"
    environment: "development"
    # ... keep existing backend config
```

### Network Architecture

**Before (Problematic):**
```
Frontend Pod → [FAILS] → External Supabase (127.0.0.1:55321)
Frontend Pod → [FAILS] → Backend Pod (192.168.5.15:8000)
```

**After (Working):**
```
Frontend Pod → [k8s ClusterIP] → Backend Pod → [host network] → External Supabase
```

## Migration Strategy

### Pre-Migration Checklist

1. **✅ Backup current database state**
   ```bash
   ./scripts/db_tools.sh backup
   ```

2. **✅ Verify existing backend auth endpoints work**
   ```bash
   curl -X POST http://localhost:8000/api/auth/login \
     -H "Content-Type: application/json" \
     -d '{"email":"uptime_test@example.com","password":"Changeme!"}'
   ```

3. **✅ Document current frontend auth flows**
   - List all components using `useAuthStore()`
   - Identify all direct `supabase` calls

### Migration Steps

#### Step 1: Backend Preparation (Safe)
1. Deploy enhanced backend endpoints
2. Verify backward compatibility
3. Test all auth flows via API directly

#### Step 2: Frontend Development Build (Local Testing)
1. Update auth store
2. Test locally with port-forwarding
3. Verify all auth components work

#### Step 3: Kubernetes Deployment
1. Deploy new frontend with simplified config
2. Verify frontend → backend connectivity
3. Run comprehensive uptime tests

#### Step 4: Cleanup
1. Remove unused Supabase frontend dependencies  
2. Update documentation
3. Remove old environment variables

### Rollback Plan

If issues occur:

1. **Quick Rollback:** Revert Helm deployment
   ```bash
   helm rollback missing-table -n missing-table
   ```

2. **Backend Rollback:** Backend endpoints remain backward compatible

3. **Frontend Rollback:** Restore previous auth store version

### Data Migration

**Good news: No data migration needed!**
- Supabase database schema unchanged
- User accounts and profiles remain intact
- JWT tokens continue to work
- Only the client-side auth flow changes

## Testing and Validation

### Comprehensive Test Plan

#### 1. Backend API Testing

```bash
# Test all auth endpoints directly
curl -X POST localhost:8000/api/auth/signup \
  -d '{"email":"test@example.com","password":"password123","display_name":"Test User"}'

curl -X POST localhost:8000/api/auth/login \
  -d '{"email":"uptime_test@example.com","password":"Changeme!"}'

curl -X GET localhost:8000/api/auth/me \
  -H "Authorization: Bearer <token>"

curl -X POST localhost:8000/api/auth/logout \
  -H "Authorization: Bearer <token>"
```

#### 2. Frontend Integration Testing

```javascript
// Test new auth store methods
const authStore = useAuthStore();

// Test signup
await authStore.signup('test@example.com', 'password123', 'Test User');

// Test login
await authStore.login('uptime_test@example.com', 'Changeme!');

// Test auth state
console.log(authStore.isAuthenticated.value);
console.log(authStore.userRole.value);

// Test logout
await authStore.logout();
```

#### 3. End-to-End Testing

```bash
# Run enhanced uptime test
cd backend && uv run python ../scripts/uptime_test.py

# Specific login test
cd backend && uv run python ../scripts/login_uptime_test.py
```

#### 4. Kubernetes Integration Testing

```bash
# Deploy and test in k8s
helm upgrade missing-table ./missing-table --namespace missing-table

# Verify internal networking
kubectl exec -n missing-table <frontend-pod> -- curl http://missing-table-backend:8000/health

# Test from browser (port-forward)
kubectl port-forward -n missing-table service/missing-table-frontend 8080:8080
```

### Test Scenarios

#### User Flows to Test:
1. **New user signup** → email verification → first login
2. **Existing user login** → profile loading → navigation
3. **Session expiry** → automatic token refresh
4. **Logout** → clean state cleanup
5. **Invalid credentials** → proper error handling
6. **Network failure** → graceful degradation

#### Component Testing:
1. **LoginForm.vue** → form submission → success/error states
2. **AuthNav.vue** → login/logout buttons → state updates
3. **Profile components** → protected routes → role checking
4. **Admin components** → role-based access → data loading

## Benefits and Trade-offs

### ✅ Benefits

#### 1. **Networking Simplification**
- **Before:** Complex k8s → external service networking
- **After:** Simple internal k8s service networking
- **Impact:** Eliminates all current connectivity issues

#### 2. **Security Improvements**
- **Before:** Supabase credentials exposed to browser
- **After:** Auth secrets contained in backend only
- **Impact:** Reduced attack surface, better credential management

#### 3. **Architecture Consistency**  
- **Before:** Mixed client-side/server-side patterns
- **After:** Consistent API-first architecture
- **Impact:** Easier to maintain, test, and extend

#### 4. **Deployment Reliability**
- **Before:** Environment-dependent networking configuration
- **After:** Consistent networking across all environments  
- **Impact:** Fewer deployment issues, easier troubleshooting

#### 5. **Performance Benefits**
- Reduced client-side JavaScript bundle (remove Supabase SDK)
- Centralized connection pooling to Supabase
- Better caching opportunities

### ⚠️ Trade-offs

#### 1. **Additional Backend Load**
- **Impact:** Backend handles all auth operations
- **Mitigation:** Use existing caching, monitoring
- **Assessment:** Minimal impact given current usage

#### 2. **Session Management Complexity**
- **Impact:** Need to handle JWT refresh properly
- **Mitigation:** Implement automatic refresh logic
- **Assessment:** Standard web app pattern

#### 3. **Development Testing**
- **Impact:** Need backend running for auth testing
- **Mitigation:** Good local development setup already exists
- **Assessment:** Consistent with existing workflow

### 📊 ROI Analysis

**Time Investment:** ~16 hours total implementation
**Time Saved:** Eliminate ongoing networking troubleshooting (~4+ hours/week)
**Security Value:** Significant improvement in auth security posture  
**Maintenance:** Simplified deployment and troubleshooting
**Technical Debt:** Reduces architectural inconsistencies

**Recommendation: Implement immediately**

## Next Steps

### Immediate Actions (Today)

1. **✅ Review this implementation plan**
2. **✅ Test existing backend auth endpoints**
3. **✅ Create implementation branch**

### Phase 1 (Tomorrow - 4 hours)
1. **Enhance backend auth endpoints**
2. **Test all endpoints with curl**
3. **Verify response formats**

### Phase 2 (Day 2 - 6 hours)  
1. **Refactor frontend auth store**
2. **Update all auth components**
3. **Test locally with port-forward**

### Phase 3 (Day 3 - 2 hours)
1. **Update Kubernetes configuration**  
2. **Deploy to k8s environment**
3. **Run comprehensive tests**

### Phase 4 (Day 4 - 3 hours)
1. **End-to-end validation**
2. **Performance testing**  
3. **Update documentation**

### Phase 5 (Day 5 - 1 hour)
1. **Final cleanup**
2. **Documentation updates**
3. **Team knowledge transfer**

---

## Conclusion

This refactor transforms the Missing Table authentication from a problematic client-side implementation to a robust, secure, and maintainable backend-centered architecture. The implementation resolves immediate Kubernetes networking issues while providing long-term architectural benefits.

The plan leverages existing backend infrastructure, minimizes changes to user-facing functionality, and creates a foundation for future authentication enhancements.

**Status: Ready for implementation**  
**Estimated completion: 5 days**  
**Risk level: Low** (leverages existing infrastructure)  
**Impact: High** (resolves critical deployment issues)