/**
 * LeagueTable.vue fetches the team list once (SB-2286).
 *
 * GET /api/teams is 1.7 MB of JSON. The page loaded it on mount, then loaded
 * it again to find the viewer's own team for the default division.
 */

import { describe, it, expect, vi } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import LeagueTable from '@/components/LeagueTable.vue';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));

const mountAsTeamMember = () => {
  const calls = [];
  mockAuthStore = {
    isAuthenticated: { value: true },
    userRole: { value: 'team-fan' },
    isAdmin: { value: false },
    userClubId: { value: null },
    userTeamId: { value: 11 },
    userCurrentTeamId: { value: 11 },
    userAgeGroupId: { value: 1 },
    userLeagueId: { value: null },
    userDivisionId: { value: null },
    preferredAgeGroupId: { value: null },
    apiRequest: vi.fn(url => {
      calls.push(url);
      if (url.endsWith('/api/teams'))
        return Promise.resolve([{ id: 11, name: 'IFA', league_id: 1 }]);
      if (url.includes('/api/seasons'))
        return Promise.resolve([
          {
            id: 1,
            name: '2026-2027',
            start_date: '2026-08-01',
            end_date: '2027-06-01',
          },
        ]);
      if (url.includes('/api/age-groups'))
        return Promise.resolve([{ id: 1, name: 'U15' }]);
      if (url.includes('/api/leagues'))
        return Promise.resolve([{ id: 1, name: 'Homegrown' }]);
      if (url.includes('/api/table'))
        return Promise.resolve({ standings: [], coverage: null });
      return Promise.resolve([]);
    }),
  };
  mount(LeagueTable, {
    global: { stubs: { PlayoffBracket: true, ClubLogo: true } },
  });
  return calls;
};

describe('LeagueTable team list (SB-2286)', () => {
  it('asks for the team list once, even when it looks up the viewer’s team', async () => {
    const calls = mountAsTeamMember();
    await flushPromises();
    await flushPromises();
    expect(calls.filter(u => u.endsWith('/api/teams'))).toHaveLength(1);
  });
});
