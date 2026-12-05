import { describe, expect, it, vi } from 'vitest';

vi.mock('@/config/supabase', () => ({
  supabaseConfig: { url: 'https://example-ref.supabase.co/', anonKey: 'anon' },
}));

import SecurityPlugin, { cspOrigin } from '@/plugins/security';

describe('CSP connect-src (SB-2028)', () => {
  it('allows the Supabase origin, so the OAuth consent page can reach Auth', () => {
    const connect = SecurityPlugin.getCSPPolicy()
      .split('; ')
      .find(d => d.startsWith('connect-src'));
    expect(connect.split(/\s+/)).toContain('https://example-ref.supabase.co');
  });

  it('cspOrigin drops paths and tolerates bad input', () => {
    expect(cspOrigin('http://localhost:55321/auth')).toBe(
      'http://localhost:55321'
    );
    expect(cspOrigin(undefined)).toBe('');
    expect(cspOrigin('not a url')).toBe('');
  });
});
