/**
 * The Tournaments tab's URLs (SB-1767): `/tournaments` is the season index,
 * `/tournaments/<id>` one tournament. The router parses them (SB-2168,
 * SB-2174); index vs detail is in router.spec.
 */

import { describe, it, expect } from 'vitest';
import { tournamentPath } from '@/utils/tournamentRoute';

describe('tournamentPath', () => {
  it('builds the index and detail paths', () => {
    expect(tournamentPath()).toBe('/tournaments');
    expect(tournamentPath(null)).toBe('/tournaments');
    expect(tournamentPath(12)).toBe('/tournaments/12');
  });

  it('builds paths the router opens on the Tournaments tab', async () => {
    const { createMemoryHistory } = await import('vue-router');
    const { createAppRouter } = await import('@/router');
    const router = createAppRouter(createMemoryHistory());
    expect(router.resolve(tournamentPath(7))).toMatchObject({
      name: 'match-center',
      params: { id: '7' },
    });
    expect(router.resolve(tournamentPath()).name).toBe('match-center');
  });
});
