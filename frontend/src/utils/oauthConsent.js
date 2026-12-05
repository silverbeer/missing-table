/**
 * Supabase OAuth 2.1 consent calls (SB-1970).
 *
 * When an OAuth client such as Claude's connector asks to act for a user,
 * Supabase sends the browser to /oauth/consent?authorization_id=<id>. This page
 * reads the request and posts the user's decision. These are the same two
 * requests supabase-js's auth.oauth.* methods make; they are made directly
 * because MT's Supabase client holds no session (MT keeps its own tokens), so
 * the user's access token is passed in.
 */

/** Supabase's authorization path for this project: /oauth/consent. */
export const isOAuthConsentPath = path => /^\/oauth\/consent\/?$/.test(path);

export class ConsentError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ConsentError';
    this.status = status;
  }
}

const authUrl = (supabaseUrl, authorizationId, suffix = '') =>
  `${supabaseUrl.replace(/\/$/, '')}/auth/v1/oauth/authorizations/${encodeURIComponent(authorizationId)}${suffix}`;

const headers = (anonKey, token) => ({
  apikey: anonKey,
  Authorization: `Bearer ${token}`,
  'Content-Type': 'application/json',
});

async function send(url, init, fetchImpl) {
  let response;
  try {
    response = await fetchImpl(url, init);
  } catch {
    throw new ConsentError(
      'Could not reach MissingTable sign-in. Check your connection and try again.'
    );
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message =
      body.msg || body.message || body.error_description || body.error;
    throw new ConsentError(
      message || `Request failed (${response.status})`,
      response.status
    );
  }
  return body;
}

/**
 * Only http(s) URLs are followed: Supabase returns the client's registered
 * redirect URI, and a javascript: or data: URL must never be navigated to.
 */
export function safeRedirect(url) {
  try {
    const parsed = new URL(url);
    return ['https:', 'http:'].includes(parsed.protocol) ? parsed.href : null;
  } catch {
    return null;
  }
}

/**
 * The pending request: client name, redirect URI and scopes. A response with
 * no authorization_id means the user already approved this client; it carries
 * only redirect_url, to send them straight back.
 */
export async function getAuthorizationDetails(
  authorizationId,
  { supabaseUrl, anonKey, token, fetchImpl = fetch }
) {
  return send(
    authUrl(supabaseUrl, authorizationId),
    { method: 'GET', headers: headers(anonKey, token) },
    fetchImpl
  );
}

/** Approve or deny; returns { redirect_url } to send the user back to the client. */
export async function decideAuthorization(
  authorizationId,
  action,
  { supabaseUrl, anonKey, token, fetchImpl = fetch }
) {
  if (action !== 'approve' && action !== 'deny') {
    throw new ConsentError(`Unknown action: ${action}`);
  }
  return send(
    authUrl(supabaseUrl, authorizationId, '/consent'),
    {
      method: 'POST',
      headers: headers(anonKey, token),
      body: JSON.stringify({ action }),
    },
    fetchImpl
  );
}

/** Scopes as Supabase sends them (one space-separated string) → a list. */
export function scopeList(scope) {
  return (scope || '').split(/\s+/).filter(Boolean);
}
