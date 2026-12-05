/**
 * Supabase OAuth consent calls (SB-1970).
 */
import { describe, it, expect, vi } from 'vitest';
import {
  ConsentError,
  decideAuthorization,
  getAuthorizationDetails,
  isOAuthConsentPath,
  safeRedirect,
  scopeList,
} from '@/utils/oauthConsent';

const opts = fetchImpl => ({
  supabaseUrl: 'https://ref.supabase.co/',
  anonKey: 'anon',
  token: 'user-token',
  fetchImpl,
});

const ok = body =>
  vi.fn(() =>
    Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve(body),
    })
  );

describe('getAuthorizationDetails', () => {
  it('reads the request as the signed-in user', async () => {
    const fetchImpl = ok({
      authorization_id: 'a1',
      client: { name: 'Claude' },
    });

    const data = await getAuthorizationDetails('a1', opts(fetchImpl));

    expect(data.client.name).toBe('Claude');
    const [url, init] = fetchImpl.mock.calls[0];
    expect(url).toBe('https://ref.supabase.co/auth/v1/oauth/authorizations/a1');
    expect(init.method).toBe('GET');
    expect(init.headers.Authorization).toBe('Bearer user-token');
    expect(init.headers.apikey).toBe('anon');
  });

  it('encodes the id', async () => {
    const fetchImpl = ok({});
    await getAuthorizationDetails('a/b?c', opts(fetchImpl));
    expect(fetchImpl.mock.calls[0][0]).toMatch(/authorizations\/a%2Fb%3Fc$/);
  });

  it('turns an error response into a ConsentError with its status', async () => {
    const fetchImpl = vi.fn(() =>
      Promise.resolve({
        ok: false,
        status: 404,
        json: () => Promise.resolve({ msg: 'not found' }),
      })
    );

    const err = await getAuthorizationDetails('a1', opts(fetchImpl)).catch(
      e => e
    );

    expect(err).toBeInstanceOf(ConsentError);
    expect(err.status).toBe(404);
    expect(err.message).toBe('not found');
  });

  it('reports a network failure plainly', async () => {
    const fetchImpl = vi.fn(() =>
      Promise.reject(new TypeError('Failed to fetch'))
    );
    await expect(
      getAuthorizationDetails('a1', opts(fetchImpl))
    ).rejects.toThrow(/Could not reach/);
  });
});

describe('decideAuthorization', () => {
  it.each(['approve', 'deny'])(
    'posts %s to the consent endpoint',
    async action => {
      const fetchImpl = ok({ redirect_url: 'https://claude.ai/cb?code=x' });

      const data = await decideAuthorization('a1', action, opts(fetchImpl));

      expect(data.redirect_url).toBe('https://claude.ai/cb?code=x');
      const [url, init] = fetchImpl.mock.calls[0];
      expect(url).toBe(
        'https://ref.supabase.co/auth/v1/oauth/authorizations/a1/consent'
      );
      expect(init.method).toBe('POST');
      expect(JSON.parse(init.body)).toEqual({ action });
    }
  );

  it('refuses any other action', async () => {
    await expect(
      decideAuthorization('a1', 'maybe', opts(ok({})))
    ).rejects.toThrow(ConsentError);
  });
});

describe('safeRedirect', () => {
  it.each([
    [
      'https://claude.ai/api/mcp/auth_callback?code=1',
      'https://claude.ai/api/mcp/auth_callback?code=1',
    ],
    ['http://localhost:6274/cb', 'http://localhost:6274/cb'],
    ['javascript:alert(1)', null],
    ['data:text/html,hi', null],
    ['not a url', null],
    [undefined, null],
  ])('%s → %s', (input, expected) => {
    expect(safeRedirect(input)).toBe(expected);
  });
});

describe('helpers', () => {
  it('splits scopes', () => {
    expect(scopeList('openid  email profile')).toEqual([
      'openid',
      'email',
      'profile',
    ]);
    expect(scopeList(undefined)).toEqual([]);
  });

  it.each([
    ['/oauth/consent', true],
    ['/oauth/consent/', true],
    ['/oauth/consentx', false],
    ['/', false],
  ])('isOAuthConsentPath(%s) is %s', (path, expected) => {
    expect(isOAuthConsentPath(path)).toBe(expected);
  });
});
