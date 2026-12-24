import { reactive, computed } from 'vue';
import { addCSRFHeader, clearCSRFToken } from '../utils/csrf';
import { getTraceHeaders } from '../utils/traceContext';
import { errorMessage } from '../utils/apiError';
import { hasAnyRole } from '../utils/roles';
import { bustApiCache } from '../utils/swCache';
import { getApiBaseUrl } from '../config/api';
import { supabase, getOAuthRedirectUrl } from '../config/supabase';
import {
  recordLogin,
  recordLoginDuration,
  recordSignup,
  recordLogout,
  recordSessionRefresh,
  recordHttpRequest,
  setFaroUser,
  clearFaroUser,
} from '../faro';

// Supabase client imported for OAuth only - regular API calls go through backend

// Every key this store writes. Losing a session removes these and nothing
// else: the theme, saved filters and dismissed prompts belong to the device,
// not to the session, and must survive an expired login (SB-245).
export const AUTH_STORAGE_KEYS = [
  'auth_token',
  'refresh_token',
  'token_expires_at',
  'auth_profile',
  'oauth_invite_code',
  'oauth_flow_type',
  'oauth_display_name',
];

// supabase-js keeps its OAuth session under sb-<project-ref>-auth-token.
const SUPABASE_SESSION_KEY = /^sb-.+-auth-token$/;

export const clearStoredAuth = () => {
  AUTH_STORAGE_KEYS.forEach(key => localStorage.removeItem(key));
  const supabaseKeys = [];
  for (let i = 0; i < localStorage.length; i++) {
    const key = localStorage.key(i);
    if (SUPABASE_SESSION_KEY.test(key)) supabaseKeys.push(key);
  }
  supabaseKeys.forEach(key => localStorage.removeItem(key));
};

// Auth store
const state = reactive({
  user: null,
  session: null,
  profile: null,
  loading: false,
  error: null,
});

// Silent-refresh machinery — module-level so it is shared across every
// useAuthStore() caller (components each invoke the factory). See SB-78.
let refreshTimer = null; // proactive 60s interval id
let refreshInFlight = null; // single-flight guard: shared in-flight refresh promise
let resumeListenersBound = false; // focus/visibilitychange bound once

// Decode a JWT's `exp` claim (epoch seconds) without verifying the signature.
// Used as a fallback when an explicit expires_at isn't available (e.g. on init
// where only the access_token survives in localStorage).
const decodeJwtExp = token => {
  try {
    const payload = JSON.parse(atob(token.split('.')[1]));
    return typeof payload.exp === 'number' ? payload.exp : null;
  } catch {
    return null;
  }
};

export const useAuthStore = () => {
  // Computed properties
  const isAuthenticated = computed(() => !!state.session);
  // SB-798: compare through hasAnyRole rather than by exact string.
  //
  // user_profiles_role_check accepts both spellings of most roles — club-fan
  // and club_fan, team-manager and team_manager — and real accounts exist under
  // each, because one signup path used to write the underscore form while the
  // others wrote the hyphen form. An exact match therefore covered only the
  // half of its audience that happened to come through the right door, and did
  // so silently: no error, just a capability quietly missing.
  //
  // isTeamManager already had a hand-rolled or-chain for exactly this reason.
  // Its neighbours did not, which is the inconsistency this removes.
  //
  // club_manager is the exception and stays a single spelling: 'club-manager'
  // is not permitted by the constraint at all.
  const isAdmin = computed(() => hasAnyRole(['admin'], state.profile?.role));
  const isClubManager = computed(() =>
    hasAnyRole(['club_manager'], state.profile?.role)
  );
  const isClubFan = computed(() =>
    hasAnyRole(['club-fan'], state.profile?.role)
  );
  const hasClubAccess = computed(() => !!state.profile?.club_id);
  const isTeamManager = computed(() =>
    hasAnyRole(['team-manager'], state.profile?.role)
  );
  const isPlayer = computed(() =>
    hasAnyRole(['team-player'], state.profile?.role)
  );
  // Players can browse all leagues/divisions but not edit
  const canBrowseAll = computed(() => isAdmin.value || isPlayer.value);
  const canManageTeam = computed(
    () => isAdmin.value || isClubManager.value || isTeamManager.value
  );
  const canManageClub = computed(() => isAdmin.value || isClubManager.value);
  const userRole = computed(() => state.profile?.role || 'team-fan');
  const userTeamId = computed(() => state.profile?.team_id);
  const userClubId = computed(() => state.profile?.club_id);

  // The user's current-season team assignment, from player_team_history via
  // /api/auth/me. Views personalize their age-group / league / division defaults
  // from this instead of falling back to the app-wide U14 constant (SB-599).
  // `current_teams` is ordered newest season first, so the first entry wins for
  // players on more than one team (e.g. outdoor + futsal).
  const currentTeam = computed(() => state.profile?.current_teams?.[0] || null);
  // Falls back to profile.team_id, which invite-code signup sets but the roster
  // manager does not.
  const userCurrentTeamId = computed(
    () => currentTeam.value?.team_id ?? state.profile?.team_id ?? null
  );
  const userAgeGroupId = computed(
    () => currentTeam.value?.age_group?.id ?? null
  );
  // The age group this account chose to open Table/Matches on (SB-1286).
  // null = no preference: views fall back to the team's, then U14.
  const preferredAgeGroupId = computed(
    () => state.profile?.preferences?.default_age_group_id ?? null
  );
  const userLeagueId = computed(() => currentTeam.value?.league?.id ?? null);
  const userDivisionId = computed(
    () => currentTeam.value?.division?.id ?? null
  );

  // Actions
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
      if (session.refresh_token) {
        localStorage.setItem('refresh_token', session.refresh_token);
      }
      // Resolve token expiry (epoch seconds): prefer the explicit value from the
      // login/refresh response, else decode it from the JWT. Persist it so a
      // proactive refresh can be scheduled even after a page reload.
      const expiresAt =
        session.expires_at || decodeJwtExp(session.access_token);
      if (expiresAt) {
        state.session.expires_at = expiresAt;
        localStorage.setItem('token_expires_at', String(expiresAt));
      }
      startTokenRefreshTimer();
    } else {
      localStorage.removeItem('auth_token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('token_expires_at');
      stopTokenRefreshTimer();
    }
  };

  // Proactive silent refresh: poll once a minute and refresh the token a few
  // minutes before it expires, so an active session never lapses to a 401.
  const startTokenRefreshTimer = () => {
    if (refreshTimer) return;
    bindResumeListeners();
    refreshTimer = setInterval(() => {
      if (state.session && isTokenExpiringSoon()) {
        refreshSession();
      }
    }, 60 * 1000);
  };

  const stopTokenRefreshTimer = () => {
    if (refreshTimer) {
      clearInterval(refreshTimer);
      refreshTimer = null;
    }
  };

  // Mobile fix: PWAs/Safari freeze timers while backgrounded, so the interval
  // above won't fire across a long suspend. Refresh on resume (tab focus /
  // becoming visible) when the token is expiring or already expired.
  const bindResumeListeners = () => {
    if (resumeListenersBound || typeof window === 'undefined') return;
    resumeListenersBound = true;
    const maybeRefresh = () => {
      if (
        typeof document !== 'undefined' &&
        document.visibilityState !== 'visible'
      ) {
        return;
      }
      if (!localStorage.getItem('refresh_token')) return;
      if (state.session && isTokenExpiringSoon()) {
        refreshSession();
      }
    };
    window.addEventListener('focus', maybeRefresh);
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', maybeRefresh);
    }
  };

  const setProfile = profile => {
    if (profile) {
      // If profile.team is null but current_teams has entries (from player_team_history),
      // populate profile.team from the first current team so all components that check
      // profile.team work for players added via roster manager.
      if (!profile.team && profile.current_teams?.length > 0) {
        profile.team = profile.current_teams[0].team;
      }
      // Derive club_id from current_teams for roster-managed players
      // whose user_profiles.club_id was never set
      if (!profile.club_id && profile.current_teams?.length > 0) {
        const club = profile.current_teams[0].team?.club;
        if (club?.id) {
          profile.club_id = club.id;
        }
      }
      localStorage.setItem('auth_profile', JSON.stringify(profile));
    } else {
      localStorage.removeItem('auth_profile');
    }
    state.profile = profile;
  };

  const signup = async (username, password, displayName, email = null) => {
    try {
      setLoading(true);
      clearError();

      const response = await fetch(`${getApiBaseUrl()}/api/auth/signup`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...getTraceHeaders(),
        },
        body: JSON.stringify({
          username,
          password,
          display_name: displayName || username,
          email, // Optional email for notifications
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        recordSignup(false, 'signup', { error_type: 'signup_failed' });
        throw new Error(errorMessage(errorData, 'Signup failed'));
      }

      const data = await response.json();
      recordSignup(true, 'signup');
      return { success: true, message: data.message || 'Signup successful!' };
    } catch (error) {
      setError(error.message);
      recordSignup(false, 'signup', { error_type: 'exception' });
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  const signupWithInvite = async (
    username,
    password,
    displayName,
    inviteCode,
    email = null
  ) => {
    try {
      setLoading(true);
      clearError();

      const response = await fetch(`${getApiBaseUrl()}/api/auth/signup`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...getTraceHeaders(),
        },
        body: JSON.stringify({
          username,
          password,
          display_name: displayName || username,
          invite_code: inviteCode,
          email, // Optional email for notifications
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        recordSignup(false, 'signup_with_invite', {
          error_type: 'signup_failed',
        });
        throw new Error(errorMessage(errorData, 'Signup failed'));
      }

      const data = await response.json();
      recordSignup(true, 'signup_with_invite');
      return { success: true, message: data.message || 'Signup successful!' };
    } catch (error) {
      setError(error.message);
      recordSignup(false, 'signup_with_invite', { error_type: 'exception' });
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  const login = async (username, password) => {
    const startTime = performance.now();
    try {
      setLoading(true);
      clearError();

      const response = await fetch(`${getApiBaseUrl()}/api/auth/login`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...getTraceHeaders(),
        },
        body: JSON.stringify({ username, password }),
      });

      const duration = performance.now() - startTime;

      if (!response.ok) {
        const errorData = await response.json();
        recordLogin(false, { error_type: 'invalid_credentials' });
        recordLoginDuration(duration, false);
        throw new Error(errorMessage(errorData, 'Login failed'));
      }

      const data = await response.json();

      setUser(data.user);
      setSession({
        access_token: data.access_token,
        refresh_token: data.refresh_token,
        expires_at: data.expires_at,
      });
      // Login endpoint returns basic user info
      setProfile(data.user);

      // Store tokens for API calls
      localStorage.setItem('auth_token', data.access_token);
      localStorage.setItem('refresh_token', data.refresh_token);

      console.log('Login successful - Basic profile set:', data.user);

      // Fetch complete profile (includes photos, personal info, etc.)
      await fetchProfile();
      console.log('Complete profile fetched:', state.profile);

      // Record successful login metrics and set user context for observability
      recordLogin(true, { user_role: data.user.role || 'team-fan' });
      recordLoginDuration(duration, true);
      setFaroUser(data.user.id, { role: data.user.role || 'team-fan' });

      return { success: true, user: data.user };
    } catch (error) {
      const duration = performance.now() - startTime;
      setError(error.message);
      recordLogin(false, { error_type: 'exception' });
      recordLoginDuration(duration, false);
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  // OAuth Social Login with Google (requires invite code for signup)
  const signInWithGoogle = async (inviteCode = null, displayName = null) => {
    try {
      setLoading(true);
      clearError();

      const redirectTo = getOAuthRedirectUrl();
      console.log('Starting Google OAuth, redirect URL:', redirectTo);

      // Store invite code and display name in localStorage to retrieve after OAuth callback
      // (OAuth state parameter is limited and can be unreliable across redirects)
      // For LOGIN flow (no invite code), we store a marker to indicate this is a login attempt
      if (inviteCode) {
        localStorage.setItem('oauth_invite_code', inviteCode);
        localStorage.setItem('oauth_flow_type', 'signup');
      } else {
        localStorage.removeItem('oauth_invite_code');
        localStorage.setItem('oauth_flow_type', 'login');
      }
      if (displayName) {
        localStorage.setItem('oauth_display_name', displayName);
      }

      const { data, error } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: {
          redirectTo,
          queryParams: {
            access_type: 'offline',
            prompt: 'consent',
          },
        },
      });

      if (error) {
        localStorage.removeItem('oauth_invite_code');
        localStorage.removeItem('oauth_display_name');
        recordLogin(false, { error_type: 'oauth_initiation_failed' });
        throw new Error(error.message);
      }

      // User will be redirected to Google, then back to our callback URL
      // The callback handler will complete the authentication
      return { success: true, url: data.url };
    } catch (error) {
      setError(error.message);
      recordLogin(false, { error_type: 'oauth_exception' });
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  // Handle OAuth callback - called after redirect back from Google
  const handleOAuthCallback = async () => {
    try {
      setLoading(true);
      clearError();

      // Retrieve invite code, flow type, and display name stored before OAuth redirect
      const inviteCode = localStorage.getItem('oauth_invite_code');
      const flowType = localStorage.getItem('oauth_flow_type') || 'signup';
      const customDisplayName = localStorage.getItem('oauth_display_name');

      // Clean up immediately
      localStorage.removeItem('oauth_invite_code');
      localStorage.removeItem('oauth_flow_type');
      localStorage.removeItem('oauth_display_name');

      const isLoginFlow = flowType === 'login' || !inviteCode;

      // Get the session from the URL hash (Supabase puts tokens there)
      const { data, error } = await supabase.auth.getSession();

      if (error) {
        throw new Error(error.message);
      }

      if (!data.session) {
        throw new Error('No session found after OAuth callback');
      }

      // DO NOT set session yet - wait for backend validation
      // The backend will verify the invite code (signup) or find existing user (login)

      // Verify with our backend and get/create user profile
      // For LOGIN: invite_code will be null, backend finds existing user
      // For SIGNUP: invite_code validates invite and creates profile
      const requestBody = {
        access_token: data.session.access_token,
        refresh_token: data.session.refresh_token,
        provider: 'google',
      };

      // Only include invite_code and display_name for signup flow
      if (!isLoginFlow && inviteCode) {
        requestBody.invite_code = inviteCode;
        requestBody.display_name = customDisplayName;
      }

      console.log(
        `OAuth callback: ${isLoginFlow ? 'LOGIN' : 'SIGNUP'} flow`,
        isLoginFlow ? '' : `invite_code: ${inviteCode}`
      );

      const response = await fetch(
        `${getApiBaseUrl()}/api/auth/oauth/callback`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${data.session.access_token}`,
            ...getTraceHeaders(),
          },
          body: JSON.stringify(requestBody),
        }
      );

      if (!response.ok) {
        const errorData = await response.json();
        // Backend rejected - sign out of Supabase to clean up
        // This removes the Supabase user created during OAuth
        try {
          await supabase.auth.signOut();
        } catch (signOutError) {
          console.warn(
            'Failed to sign out of Supabase after rejection:',
            signOutError
          );
        }
        throw new Error(errorMessage(errorData, 'OAuth callback failed'));
      }

      const userData = await response.json();

      // Only NOW set the session - after backend validation succeeded
      setSession({
        access_token: data.session.access_token,
        refresh_token: data.session.refresh_token,
      });

      setUser(userData.user);
      setProfile(userData.user);

      // Record successful OAuth login
      recordLogin(true, {
        user_role: userData.user.role || 'team-fan',
        provider: 'google',
      });
      setFaroUser(userData.user.id, { role: userData.user.role || 'team-fan' });

      return { success: true, user: userData.user };
    } catch (error) {
      setError(error.message);
      recordLogin(false, { error_type: 'oauth_callback_failed' });
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  const logout = async () => {
    try {
      setLoading(true);

      // Call backend logout endpoint using plain fetch (not apiCall to avoid infinite loop)
      const token = localStorage.getItem('auth_token');
      if (token) {
        try {
          await fetch(`${getApiBaseUrl()}/api/auth/logout`, {
            method: 'POST',
            headers: {
              Authorization: `Bearer ${token}`,
              'Content-Type': 'application/json',
            },
          });
        } catch (e) {
          // Ignore logout endpoint errors - we'll clear local state anyway
          console.warn('Logout endpoint error (ignored):', e);
        }
      }

      // Clear local state regardless of API response
      stopTokenRefreshTimer();
      setUser(null);
      setSession(null);
      setProfile(null);
      clearStoredAuth();
      clearCSRFToken();

      // Record logout metric and clear user context
      recordLogout();
      clearFaroUser();

      return { success: true };
    } catch (error) {
      // Still clear local state on error
      setUser(null);
      setSession(null);
      setProfile(null);
      clearStoredAuth();
      setError(error.message);
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  const forceLogout = () => {
    // Force clear all auth state without async calls
    stopTokenRefreshTimer();
    state.user = null;
    state.session = null;
    state.profile = null;
    state.loading = false;
    state.error = null;
    clearStoredAuth();
  };

  const fetchProfile = async () => {
    try {
      if (!state.session) return;

      const response = await apiCall(`${getApiBaseUrl()}/api/auth/me`);
      if (response && response.success) {
        setProfile(response.user.profile);
        return response.user.profile;
      } else {
        console.warn('No profile found for user');
        return null;
      }
    } catch (error) {
      console.error('Error fetching profile:', error);
      setError(error.message);
    }
  };

  // Save a partial preferences update (null clears a key). Deliberately does
  // not toggle state.loading: ProfileRouter swaps the whole page for a spinner
  // on that flag, which a single dropdown change should not do (SB-1286).
  const updatePreferences = async changes => {
    try {
      const response = await apiCall(`${getApiBaseUrl()}/api/auth/profile`, {
        method: 'PUT',
        body: JSON.stringify({ preferences: changes }),
      });
      if (!response?.success) {
        throw new Error(errorMessage(response, 'Could not save preferences'));
      }
      const merged = { ...(state.profile?.preferences || {}) };
      for (const [key, value] of Object.entries(changes)) {
        if (value === null || value === undefined) delete merged[key];
        else merged[key] = value;
      }
      if (state.profile) state.profile.preferences = merged;
      return { success: true };
    } catch (error) {
      return { success: false, error: error.message };
    }
  };

  const updateProfile = async updates => {
    try {
      setLoading(true);
      clearError();

      const response = await apiCall(`${getApiBaseUrl()}/api/auth/profile`, {
        method: 'PUT',
        body: JSON.stringify({
          ...updates,
          updated_at: new Date().toISOString(),
        }),
      });

      if (response && response.success) {
        // Refresh profile
        await fetchProfile();
        return { success: true, data: response.data };
      } else {
        throw new Error(errorMessage(response, 'Profile update failed'));
      }
    } catch (error) {
      setError(error.message);
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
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

      // Don't set session until verification succeeds
      // This prevents showing authenticated content while verifying

      // Get current user info from backend (verify token)
      const response = await fetch(`${getApiBaseUrl()}/api/auth/me`, {
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
          ...getTraceHeaders(),
        },
      });

      if (response.ok) {
        const data = await response.json();
        if (data && data.success) {
          setUser(data.user);
          // /api/auth/me returns role/team_id nested in user.profile
          const profileData = data.user.profile || data.user;
          setProfile(profileData);
          setSession({ access_token: token }); // Only set session after verification
          console.log('Initialize - Profile loaded:', profileData);
        } else {
          // Invalid response, clear the stored session
          clearStoredAuth();
        }
      } else if (response.status === 401) {
        // Token expired, try to refresh
        const refreshToken = localStorage.getItem('refresh_token');
        if (refreshToken) {
          const refreshResult = await refreshSession();
          if (refreshResult.success) {
            // Retry initialization with new token
            const newToken = localStorage.getItem('auth_token');
            const retryResponse = await fetch(
              `${getApiBaseUrl()}/api/auth/me`,
              {
                headers: {
                  Authorization: `Bearer ${newToken}`,
                  'Content-Type': 'application/json',
                  ...getTraceHeaders(),
                },
              }
            );
            if (retryResponse.ok) {
              const retryData = await retryResponse.json();
              if (retryData && retryData.success) {
                setUser(retryData.user);
                const profileData = retryData.user.profile || retryData.user;
                setProfile(profileData);
                setSession({ access_token: newToken });
                console.log(
                  'Initialize - Profile loaded after refresh:',
                  profileData
                );
                return;
              }
            }
          }
          if (refreshResult.transient) {
            // Server unreachable on boot (offline / waking). Keep the
            // still-valid tokens so a later reload restores the session rather
            // than forcing a needless re-login.
            return;
          }
        }
        // Genuine auth failure or no refresh token — clear the stored session.
        clearStoredAuth();
      } else {
        // Other error, clear the stored session
        clearStoredAuth();
      }
    } catch (error) {
      console.error('Auth initialization error:', error);
      clearStoredAuth();
    } finally {
      setLoading(false);
    }
  };

  // API helpers with auth headers
  const getAuthHeaders = () => {
    const token = localStorage.getItem('auth_token');
    return {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
      ...getTraceHeaders(), // Include session_id and request_id for distributed tracing
    };
  };

  // SB-118: abort hung requests (e.g. dead mobile signal) so callers fail
  // fast instead of leaving saving/loading spinners stuck indefinitely.
  const API_TIMEOUT_MS = 30000;

  const fetchWithTimeout = async (endpoint, options = {}) => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), API_TIMEOUT_MS);
    try {
      // Caller-supplied signal (spread after ours) takes precedence
      return await fetch(endpoint, { signal: controller.signal, ...options });
    } catch (err) {
      if (err.name === 'AbortError') {
        throw new Error(
          'Request timed out. Check your connection and try again.',
          { cause: err }
        );
      }
      throw err;
    } finally {
      clearTimeout(timer);
    }
  };

  // NEW: Simple API call helper with auth headers
  const apiCall = async (endpoint, options = {}) => {
    const startTime = performance.now();
    const method = options.method || 'GET';
    const token = localStorage.getItem('auth_token');
    const traceHeaders = getTraceHeaders(); // Generate trace IDs for this request
    const defaultHeaders = { ...traceHeaders };

    // Only set Content-Type for non-FormData requests
    // FormData needs the browser to set Content-Type with boundary automatically
    if (!(options.body instanceof FormData)) {
      defaultHeaders['Content-Type'] = 'application/json';
    }

    if (token) {
      defaultHeaders.Authorization = `Bearer ${token}`;
    }

    let response = await fetchWithTimeout(endpoint, {
      ...options,
      cache: 'no-store',
      headers: {
        ...defaultHeaders,
        ...options.headers,
      },
    });

    let duration = performance.now() - startTime;

    if (response.status === 401) {
      // Token expired, try refresh
      const refreshResult = await refreshSession();
      const retryToken = refreshResult.success
        ? localStorage.getItem('auth_token')
        : null;
      if (retryToken) {
        // Retry original request. The refreshed token must win over the
        // caller's headers: apiRequest passes the expired Authorization in
        // options.headers, and letting it override would 401 the retry.
        response = await fetchWithTimeout(endpoint, {
          ...options,
          cache: 'no-store',
          headers: {
            ...defaultHeaders,
            ...options.headers,
            Authorization: `Bearer ${retryToken}`,
          },
        });
        duration = performance.now() - startTime;
        if (response.status === 401) {
          // The refresh succeeded, so the session is valid — a 401 here is
          // not "your session expired" (e.g. a transient backend failure
          // verifying the token). Surface it without destroying the session.
          recordHttpRequest(endpoint, method, 401, duration);
          const err = new Error(
            'Could not authorize this request. Please try again.'
          );
          err.status = 401;
          throw err;
        }
        // Any other retry outcome goes through the normal handling below.
      } else {
        recordHttpRequest(endpoint, method, 401, duration);
        // A transient refresh failure (network/5xx) leaves the refresh token
        // intact — don't destroy the session over a blip; surface a retryable
        // error so the caller can try again once connectivity returns.
        if (refreshResult.transient) {
          throw new Error('Could not reach the server. Please try again.');
        }
        // Genuine auth failure — refreshSession already cleared state; finish the
        // logout for CSRF/Faro cleanup, then send the user back to login.
        await logout();
        throw new Error('Session expired. Please log in again.');
      }
    }

    // Record HTTP request metrics
    recordHttpRequest(endpoint, method, response.status, duration);

    if (!response.ok) {
      const error = await response
        .json()
        .catch(() => ({ message: 'Network error' }));
      // Handle FastAPI validation errors (422) where detail is an array
      let errorMessage = 'Request failed';
      if (Array.isArray(error.detail)) {
        // Extract message(s) from validation error array
        errorMessage = error.detail
          .map(e => e.msg || e.message || JSON.stringify(e))
          .join('; ');
      } else if (typeof error.detail === 'string') {
        errorMessage = error.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
      // Callers that word errors by status (chat posting, SB-1324) read it here.
      const err = new Error(errorMessage);
      err.status = response.status;
      throw err;
    }

    // The service worker serves the read APIs with StaleWhileRevalidate, so a
    // re-fetch that follows a write would be answered from the pre-write cache
    // — the admin's own change would not show up until a reload (SB-902).
    if (method !== 'GET') await bustApiCache();

    if (
      response.status === 204 ||
      response.headers.get('content-length') === '0'
    ) {
      return null;
    }
    return response.json();
  };

  const isTokenExpiringSoon = () => {
    if (!state.session?.expires_at) return false;
    const expiresAt = new Date(state.session.expires_at * 1000);
    const now = new Date();
    const timeUntilExpiry = expiresAt.getTime() - now.getTime();
    // Return true if token expires in less than 5 minutes
    return timeUntilExpiry < 5 * 60 * 1000;
  };

  // Hard-clear all auth state. Only ever called on a *genuine* auth failure
  // (missing or server-rejected refresh token) — never on a transient
  // network/server blip, which would otherwise throw away a still-valid token.
  const clearAuthState = () => {
    setUser(null);
    setSession(null);
    setProfile(null);
    clearStoredAuth();
  };

  // Refresh the access token. Returns:
  //   { success: true }
  //   { success: false, transient: true }  — network down / 5xx / 429; the
  //       refresh token is untouched so a later attempt can recover.
  //   { success: false, transient: false } — refresh token genuinely rejected;
  //       auth state is cleared and the user must log in again.
  // The transient/genuine split exists because the proactive timer (and resume
  // listeners) can fire on wake-from-sleep *before* connectivity is restored:
  // a thrown fetch must NOT be mistaken for "your session is invalid". (SB-78)
  const refreshSession = async () => {
    // Single-flight: with refresh-token rotation enabled, two concurrent
    // refreshes would send the same token twice — the second send uses an
    // already-rotated token and gets rejected, forcing a spurious logout.
    // Share one in-flight promise so parallel callers await the same result.
    if (refreshInFlight) return refreshInFlight;

    refreshInFlight = (async () => {
      try {
        const refreshToken = localStorage.getItem('refresh_token');
        if (!refreshToken) {
          // Nothing to refresh with — genuinely unauthenticated.
          clearAuthState();
          recordSessionRefresh(false);
          return {
            success: false,
            transient: false,
            error: 'No refresh token',
          };
        }

        let response;
        try {
          response = await fetch(`${getApiBaseUrl()}/api/auth/refresh`, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              ...getTraceHeaders(),
            },
            body: JSON.stringify({ refresh_token: refreshToken }),
          });
        } catch (networkError) {
          // No response at all — almost always transient connectivity (e.g. the
          // proactive timer firing on wake-from-sleep before wifi reconnects).
          // Keep the still-valid refresh token; the next attempt recovers.
          recordSessionRefresh(false);
          return {
            success: false,
            transient: true,
            error: networkError.message,
          };
        }

        if (response.ok) {
          const data = await response.json();
          setSession(data.session);
          recordSessionRefresh(true);
          return { success: true };
        }

        recordSessionRefresh(false);
        // Only a real auth rejection means the refresh token is dead. 5xx / 429
        // are server-side hiccups, not the token's fault — retry later.
        if (response.status === 401 || response.status === 403) {
          clearAuthState();
          return {
            success: false,
            transient: false,
            error: 'Refresh token rejected',
          };
        }
        return {
          success: false,
          transient: true,
          error: `Token refresh failed: ${response.status}`,
        };
      } finally {
        refreshInFlight = null;
      }
    })();

    return refreshInFlight;
  };

  const apiRequest = async (url, options = {}) => {
    // For FormData, don't set Content-Type - browser sets it with boundary
    const isFormData = options.body instanceof FormData;
    const token = localStorage.getItem('auth_token');

    let headers = {
      Authorization: `Bearer ${token}`,
      ...getTraceHeaders(), // Include trace IDs for distributed tracing
      ...options.headers,
    };

    // Only add Content-Type for non-FormData requests
    if (!isFormData) {
      headers['Content-Type'] = 'application/json';
    }

    if (
      ['POST', 'PUT', 'DELETE', 'PATCH'].includes(options.method?.toUpperCase())
    ) {
      headers = await addCSRFHeader(headers);
    }

    // Use the simpler apiCall helper
    return apiCall(url, { ...options, headers });
  };

  // Takes only the identifier. It used to accept an email for an account
  // that had none, which the API would store and send the reset link to —
  // an account takeover for anyone who knew a username (SB-1129).
  const requestPasswordReset = async identifier => {
    try {
      setLoading(true);
      clearError();

      const body = { identifier };

      const response = await fetch(
        `${getApiBaseUrl()}/api/auth/forgot-password`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...getTraceHeaders(),
          },
          body: JSON.stringify(body),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(errorMessage(data, 'Request failed'));
      }

      return {
        success: true,
        message: data.message,
      };
    } catch (error) {
      setError(error.message);
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  const resetPassword = async (token, newPassword) => {
    try {
      setLoading(true);
      clearError();

      const response = await fetch(
        `${getApiBaseUrl()}/api/auth/reset-password`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...getTraceHeaders(),
          },
          body: JSON.stringify({ token, new_password: newPassword }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(errorMessage(data, 'Password reset failed'));
      }

      return { success: true, message: data.message };
    } catch (error) {
      setError(error.message);
      return { success: false, error: error.message };
    } finally {
      setLoading(false);
    }
  };

  const checkUsernameAvailability = async username => {
    try {
      const response = await fetch(
        `${getApiBaseUrl()}/api/auth/username-available/${username}`,
        {
          method: 'GET',
          headers: {
            'Content-Type': 'application/json',
            ...getTraceHeaders(),
          },
        }
      );

      if (!response.ok) {
        throw new Error('Failed to check username availability');
      }

      const data = await response.json();
      return data; // Returns { available, message, suggestions? }
    } catch (error) {
      console.error('Username availability check error:', error);
      return { available: false, message: 'Error checking username' };
    }
  };

  return {
    // State
    state,

    // Computed
    isAuthenticated,
    isAdmin,
    isClubManager,
    isClubFan,
    hasClubAccess,
    isTeamManager,
    isPlayer,
    canBrowseAll,
    canManageTeam,
    canManageClub,
    userRole,
    userTeamId,
    userClubId,
    currentTeam,
    userCurrentTeamId,
    userAgeGroupId,
    preferredAgeGroupId,
    userLeagueId,
    userDivisionId,

    // Actions
    signup,
    signupWithInvite,
    login,
    signInWithGoogle,
    handleOAuthCallback,
    logout,
    forceLogout,
    fetchProfile,
    updatePreferences,
    updateProfile,
    initialize,
    setError,
    clearError,

    // Helpers
    getAuthHeaders,
    apiRequest,
    apiCall,
    setSession,
    refreshSession,
    isTokenExpiringSoon,
    checkUsernameAvailability,
    requestPasswordReset,
    resetPassword,
  };
};
