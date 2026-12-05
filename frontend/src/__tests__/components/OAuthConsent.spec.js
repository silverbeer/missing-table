/**
 * OAuth consent page (SB-1970): a connector such as Claude asks to act for the
 * signed-in user; they allow or deny, and go back to the connector.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/supabase', () => ({
  supabaseConfig: { url: 'https://ref.supabase.co', anonKey: 'anon' },
}));

import OAuthConsent from '@/components/OAuthConsent.vue';

const DETAILS = {
  authorization_id: 'a1',
  client: { name: 'Claude' },
  redirect_uri: 'https://claude.ai/api/mcp/auth_callback',
  scope: 'email',
};

const respond = (...bodies) => {
  const queue = [...bodies];
  return vi.fn(() => {
    const [status, body] = queue.shift();
    return Promise.resolve({
      ok: status < 400,
      status,
      json: () => Promise.resolve(body),
    });
  });
};

const mountWith = async (fetchImpl, props = {}) => {
  const navigate = vi.fn();
  const wrapper = mount(OAuthConsent, {
    props: { authorizationId: 'a1', navigate, fetchImpl, ...props },
  });
  await flushPromises();
  return { wrapper, navigate };
};

describe('OAuthConsent', () => {
  beforeEach(() => {
    mockAuthStore = {
      state: {
        session: { access_token: 'user-token' },
        profile: { username: 'tom' },
      },
      isTokenExpiringSoon: vi.fn(() => false),
      refreshSession: vi.fn(),
      logout: vi.fn(),
    };
  });

  it('names the app, the account and what it may do', async () => {
    const { wrapper } = await mountWith(respond([200, DETAILS]));

    expect(wrapper.find('[data-testid="oauth-consent-title"]').text()).toBe(
      'Connect Claude to MissingTable'
    );
    expect(wrapper.text()).toContain('Signed in as tom');
    expect(wrapper.text()).toContain(
      "can't change matches, teams or your account"
    );
    expect(wrapper.text()).toContain('claude.ai');
  });

  it('allowing sends the user back with the code', async () => {
    const fetchImpl = respond(
      [200, DETAILS],
      [200, { redirect_url: 'https://claude.ai/cb?code=xyz' }]
    );
    const { wrapper, navigate } = await mountWith(fetchImpl);

    await wrapper
      .find('[data-testid="oauth-consent-approve"]')
      .trigger('click');
    await flushPromises();

    expect(JSON.parse(fetchImpl.mock.calls[1][1].body)).toEqual({
      action: 'approve',
    });
    expect(navigate).toHaveBeenCalledWith('https://claude.ai/cb?code=xyz');
  });

  it('denying sends the user back too', async () => {
    const fetchImpl = respond(
      [200, DETAILS],
      [200, { redirect_url: 'https://claude.ai/cb?error=access_denied' }]
    );
    const { wrapper, navigate } = await mountWith(fetchImpl);

    await wrapper.find('[data-testid="oauth-consent-deny"]').trigger('click');
    await flushPromises();

    expect(JSON.parse(fetchImpl.mock.calls[1][1].body)).toEqual({
      action: 'deny',
    });
    expect(navigate).toHaveBeenCalledWith(
      'https://claude.ai/cb?error=access_denied'
    );
  });

  it('an app already approved goes straight back', async () => {
    const { wrapper, navigate } = await mountWith(
      respond([200, { redirect_url: 'https://claude.ai/cb?code=again' }])
    );

    expect(navigate).toHaveBeenCalledWith('https://claude.ai/cb?code=again');
    expect(wrapper.find('[data-testid="oauth-consent-approve"]').exists()).toBe(
      false
    );
  });

  it('never follows a non-http return address', async () => {
    const fetchImpl = respond(
      [200, DETAILS],
      [200, { redirect_url: 'javascript:alert(1)' }]
    );
    const { wrapper, navigate } = await mountWith(fetchImpl);

    await wrapper
      .find('[data-testid="oauth-consent-approve"]')
      .trigger('click');
    await flushPromises();

    expect(navigate).not.toHaveBeenCalled();
    expect(
      wrapper.find('[data-testid="oauth-consent-error"]').text()
    ).toContain('invalid return address');
  });

  it('an expired request says to start again', async () => {
    const { wrapper } = await mountWith(
      respond([404, { msg: 'authorization not found' }])
    );

    expect(
      wrapper.find('[data-testid="oauth-consent-error"]').text()
    ).toContain('expired');
  });

  it('a link without an authorization id makes no request', async () => {
    const fetchImpl = respond();
    const { wrapper } = await mountWith(fetchImpl, { authorizationId: '' });

    expect(fetchImpl).not.toHaveBeenCalled();
    expect(
      wrapper.find('[data-testid="oauth-consent-error"]').text()
    ).toContain('missing');
  });

  it('refreshes a token about to expire before asking', async () => {
    mockAuthStore.isTokenExpiringSoon = vi.fn(() => true);
    mockAuthStore.refreshSession = vi.fn(async () => {
      mockAuthStore.state.session = { access_token: 'fresh-token' };
    });
    const fetchImpl = respond([200, DETAILS]);

    await mountWith(fetchImpl);

    expect(mockAuthStore.refreshSession).toHaveBeenCalled();
    expect(fetchImpl.mock.calls[0][1].headers.Authorization).toBe(
      'Bearer fresh-token'
    );
  });

  it('"Not you?" signs out and comes back to sign in again', async () => {
    const { wrapper, navigate } = await mountWith(respond([200, DETAILS]));

    await wrapper.find('[data-testid="oauth-consent-switch"]').trigger('click');
    await flushPromises();

    expect(mockAuthStore.logout).toHaveBeenCalled();
    expect(navigate).toHaveBeenCalled();
  });
});
