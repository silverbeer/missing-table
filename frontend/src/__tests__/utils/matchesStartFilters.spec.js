import { describe, it, expect } from 'vitest';
import {
  addressFromProps,
  earlyFilters,
  namedFilters,
  readsMemory,
  rowFilters,
  startFilters,
} from '@/utils/matchesStartFilters';

const AGE_GROUPS = [
  { id: 1, name: 'U13' },
  { id: 2, name: 'U14' },
  { id: 3, name: 'U15' },
];
const SEASONS = [{ id: 3 }, { id: 4 }];
const CLUBS = [{ id: 10 }, { id: 20 }];
// Club 10 fields two U15 teams: one in Homegrown (league 1, conference 100),
// one in Academy (league 2, conference 200).
const TEAMS = [
  {
    id: 501,
    club_id: 10,
    divisions_by_age_group_all: { 3: [{ id: 100, league_id: 1 }] },
  },
  {
    id: 502,
    club_id: 10,
    divisions_by_age_group_all: { 3: [{ id: 200, league_id: 2 }] },
  },
  {
    id: 601,
    club_id: 20,
    divisions_by_age_group_all: { 3: [{ id: 100, league_id: 1 }] },
  },
];

// Opening the tab: no address at all.
const NO_ADDRESS = addressFromProps({
  filterKey: 0,
  initialViewTab: null,
  initialAgeGroupId: null,
  initialSeasonId: null,
  initialMatchTypeId: undefined,
  initialLeagueId: null,
  initialDivisionId: null,
  initialDivisionIds: null,
  initialClubId: null,
  initialTeamId: null,
});
const link = fields => ({ ...NO_ADDRESS, filterKey: 1, ...fields });
const NO_PROFILE = {
  preferredAgeGroupId: null,
  teamAgeGroupId: null,
  clubId: null,
};

const start = overrides =>
  startFilters({
    address: NO_ADDRESS,
    saved: null,
    profile: NO_PROFILE,
    current: { ageGroupId: 2, clubId: null },
    ageGroups: AGE_GROUPS,
    seasons: SEASONS,
    clubs: CLUBS,
    teams: TEAMS,
    ...overrides,
  });

describe('readsMemory (SB-1112, SB-2172)', () => {
  it('reads memory when the tab is opened plainly', () => {
    expect(readsMemory(NO_ADDRESS)).toBe(true);
  });

  it('reads memory for a link that names filters but no schedule', () => {
    expect(readsMemory(link({ ageGroupId: 3, seasonId: 4 }))).toBe(true);
  });

  it.each([
    ['team', { teamId: 501 }],
    ['club', { clubId: 10 }],
    ['league', { leagueId: 1 }],
    ['conference', { divisionId: 100 }],
  ])('ignores memory for a link that names a %s', (_, fields) => {
    expect(readsMemory(link(fields))).toBe(false);
  });

  it('ignores schedule fields that arrive without a link', () => {
    expect(readsMemory({ ...NO_ADDRESS, teamId: 501 })).toBe(true);
  });
});

describe('namedFilters', () => {
  it('names nothing without a link', () => {
    expect(
      Object.values(namedFilters({ ...NO_ADDRESS, ageGroupId: 3 }))
    ).toEqual([false, false, false, false, false]);
  });

  it('treats a null competition as named — it means every competition', () => {
    expect(namedFilters(link({ matchTypeId: null })).matchTypeId).toBe(true);
    expect(namedFilters(link({})).matchTypeId).toBe(false);
  });
});

describe('earlyFilters (SB-599, SB-1286)', () => {
  it('opens on the preferred age group before the team one', () => {
    expect(
      earlyFilters({
        address: NO_ADDRESS,
        profile: { ...NO_PROFILE, preferredAgeGroupId: 1, teamAgeGroupId: 3 },
      })
    ).toEqual({ ageGroupId: 1 });
  });

  it("falls back to the team's age group", () => {
    expect(
      earlyFilters({
        address: NO_ADDRESS,
        profile: { ...NO_PROFILE, teamAgeGroupId: 3 },
      })
    ).toEqual({ ageGroupId: 3 });
  });

  it('leaves the age group to an address that names one', () => {
    expect(
      earlyFilters({
        address: link({ ageGroupId: 1 }),
        profile: { ...NO_PROFILE, preferredAgeGroupId: 3 },
      })
    ).toEqual({});
  });

  it("pre-selects the viewer's club", () => {
    expect(
      earlyFilters({
        address: NO_ADDRESS,
        profile: { ...NO_PROFILE, clubId: 10 },
      })
    ).toEqual({ clubId: 10 });
  });

  it('decides nothing for a signed-out viewer', () => {
    expect(earlyFilters({ address: NO_ADDRESS, profile: NO_PROFILE })).toEqual(
      {}
    );
  });
});

describe('startFilters', () => {
  it('changes nothing on a plain open with no memory', () => {
    expect(start()).toEqual({});
  });

  it('leaves a team fetchTeams auto-selected alone', () => {
    expect(start()).not.toHaveProperty('teamId');
  });

  describe('a stale age group (SB-1286)', () => {
    it('falls through to the next rung when the preference is gone', () => {
      expect(
        start({
          current: { ageGroupId: 99, clubId: null },
          profile: {
            ...NO_PROFILE,
            preferredAgeGroupId: 99,
            teamAgeGroupId: 3,
          },
        })
      ).toEqual({ ageGroupId: 3 });
    });

    it('falls back to U14 when no rung exists', () => {
      expect(start({ current: { ageGroupId: 99, clubId: null } })).toEqual({
        ageGroupId: 2,
      });
    });

    it('leaves the age group alone when the address names one', () => {
      expect(
        start({
          address: { ...NO_ADDRESS, ageGroupId: 99 },
          current: { ageGroupId: 99, clubId: null },
        })
      ).toEqual({});
    });
  });

  describe('a link', () => {
    it("applies the address's filters and view", () => {
      expect(
        start({
          address: link({
            viewTab: 'all',
            ageGroupId: 3,
            seasonId: 4,
            matchTypeId: 'qualifying',
          }),
        })
      ).toEqual({
        viewTab: 'all',
        ageGroupId: 3,
        seasonId: 4,
        matchTypeId: 'qualifying',
      });
    });

    it('opens My Club for a link to a team', () => {
      expect(start({ address: link({ teamId: 501 }) })).toMatchObject({
        viewTab: 'myclub',
        clubId: 10,
        teamId: '501',
      });
    });

    it('keeps an explicit view over the My Club default', () => {
      expect(
        start({ address: link({ teamId: 501, viewTab: 'all' }) }).viewTab
      ).toBe('all');
    });

    it("keeps the viewer's club when the linked team has one already set", () => {
      const patch = start({
        address: link({ teamId: 601 }),
        current: { ageGroupId: 3, clubId: 10 },
      });
      expect(patch.teamId).toBe('601');
      expect(patch).not.toHaveProperty('clubId');
    });

    it('finds the club team by league and conference', () => {
      expect(
        start({
          address: link({ clubId: 10, ageGroupId: 3, leagueId: 2 }),
        })
      ).toMatchObject({ clubId: 10, leagueId: 2, teamId: '502' });
    });

    it('uses the conference to pick between two teams in one league', () => {
      const teams = [
        ...TEAMS,
        {
          id: 503,
          club_id: 10,
          divisions_by_age_group_all: { 3: [{ id: 101, league_id: 1 }] },
        },
      ];
      expect(
        start({
          teams,
          address: link({
            clubId: 10,
            ageGroupId: 3,
            leagueId: 1,
            divisionId: 101,
          }),
        }).teamId
      ).toBe('503');
    });

    it('never applies the conference as a filter (SB-1116)', () => {
      const patch = start({
        address: link({
          clubId: 10,
          ageGroupId: 3,
          leagueId: 1,
          divisionId: 100,
        }),
      });
      expect(patch).not.toHaveProperty('divisionId');
      expect(patch).not.toHaveProperty('divisionIds');
    });

    it('sets no team when none matches', () => {
      expect(start({ address: link({ teamId: 999 }) })).toEqual({
        viewTab: 'myclub',
      });
    });
  });

  describe('memory (SB-1112)', () => {
    const SAVED = {
      ageGroupId: 3,
      seasonId: 4,
      viewTab: 'myclub',
      clubId: 20,
      teamId: 601,
    };

    it('restores every remembered filter that still exists', () => {
      expect(start({ saved: SAVED })).toEqual({
        ageGroupId: 3,
        ageGroupTouched: true,
        seasonId: 4,
        viewTab: 'myclub',
        clubId: 20,
        teamId: '601',
      });
    });

    it('drops remembered ids that no longer exist', () => {
      expect(
        start({
          saved: { ageGroupId: 99, seasonId: 99, clubId: 99, teamId: 999 },
        })
      ).toEqual({});
    });

    it('ignores a remembered view it does not know', () => {
      expect(start({ saved: { viewTab: 'standings' } })).toEqual({});
    });

    it('lets an address beat memory on the filters it names (SB-2172)', () => {
      expect(
        start({
          address: link({ ageGroupId: 1, viewTab: 'all' }),
          saved: SAVED,
        })
      ).toEqual({
        ageGroupId: 1,
        viewTab: 'all',
        seasonId: 4,
        clubId: 20,
        teamId: '601',
      });
    });

    it('beats the profile age group, and says so', () => {
      const patch = start({
        profile: { ...NO_PROFILE, preferredAgeGroupId: 1 },
        current: { ageGroupId: 1, clubId: null },
        saved: { ageGroupId: 3 },
      });
      expect(patch).toEqual({ ageGroupId: 3, ageGroupTouched: true });
    });
  });
});

describe('rowFilters', () => {
  const VISIBLE = [{ id: 100 }, { id: 200 }];
  const CHIPS = [null, 'qualifying', 5, 6];
  const rows = overrides =>
    rowFilters({
      address: NO_ADDRESS,
      saved: null,
      matchTypeId: null,
      visibleDivisions: VISIBLE,
      chipValues: CHIPS,
      ...overrides,
    });

  it('changes nothing with no address and no memory', () => {
    expect(rows()).toEqual({});
  });

  it("keeps the address's divisions that are on screen", () => {
    expect(rows({ address: link({ divisionIds: [100, 300] }) })).toEqual({
      divisionIds: [100],
    });
  });

  it('lands on every division when none of them are on screen', () => {
    expect(rows({ address: link({ divisionIds: [300] }) })).toEqual({
      divisionIds: [],
    });
  });

  it('restores remembered divisions that are on screen', () => {
    expect(rows({ saved: { divisionIds: [200, 300] } })).toMatchObject({
      divisionIds: [200],
    });
  });

  it("prefers the address's divisions over memory", () => {
    expect(
      rows({
        address: link({ divisionIds: [100] }),
        saved: { divisionIds: [200] },
      }).divisionIds
    ).toEqual([100]);
  });

  it('clears a linked competition that has no chip', () => {
    expect(rows({ address: link({ matchTypeId: 7 }), matchTypeId: 7 })).toEqual(
      { matchTypeId: null }
    );
  });

  it('keeps a linked competition that has a chip', () => {
    expect(rows({ address: link({ matchTypeId: 5 }), matchTypeId: 5 })).toEqual(
      {}
    );
  });

  it('restores a remembered competition only when it has a chip', () => {
    expect(rows({ saved: { matchTypeId: 6 } })).toMatchObject({
      matchTypeId: 6,
    });
    expect(rows({ saved: { matchTypeId: 7 } })).not.toHaveProperty(
      'matchTypeId'
    );
  });

  it('restores a remembered "every competition"', () => {
    expect(rows({ saved: {}, matchTypeId: 5 })).toEqual({
      divisionIds: [],
      matchTypeId: null,
    });
  });
});
