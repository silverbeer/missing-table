/**
 * tournamentDays.js — day navigation, URL state and venue time (SB-1865).
 */

import { describe, it, expect } from 'vitest';
import {
  adjacentDay,
  conferenceDisplayName,
  dateKeyInZone,
  dayChipParts,
  formatKickoff,
  groupByTimeSlot,
  groupDisplayLabel,
  groupsForLeague,
  groupsForStage,
  hasTournamentView,
  leagueBadge,
  leagueFromParam,
  offeredGroupsFor,
  pickDefaultDay,
  readTournamentQuery,
  rememberedTournamentView,
  tournamentQueryString,
  tournamentViewToRemember,
  venueTimeZone,
} from '@/utils/tournamentDays';

const DAYS = [
  { date: '2026-12-02', count: 172 },
  { date: '2026-12-03', count: 156 },
  { date: '2026-12-04', count: 142 },
];

describe('pickDefaultDay', () => {
  it('opens on today when the tournament plays today', () => {
    expect(pickDefaultDay(DAYS, '2026-12-03')).toBe('2026-12-03');
  });

  it('opens on the first day when today is not a tournament day', () => {
    expect(pickDefaultDay(DAYS, '2026-11-28')).toBe('2026-12-02');
    expect(pickDefaultDay(DAYS, null)).toBe('2026-12-02');
  });

  it('honours a wanted day the tournament plays, and ignores one it does not', () => {
    expect(pickDefaultDay(DAYS, '2026-12-03', '2026-12-04')).toBe('2026-12-04');
    expect(pickDefaultDay(DAYS, '2026-12-03', '2026-12-25')).toBe('2026-12-03');
  });

  it('is null when there are no days (unknown is not a day)', () => {
    expect(pickDefaultDay(null, '2026-12-03')).toBe(null);
    expect(pickDefaultDay([], '2026-12-03')).toBe(null);
  });
});

describe('adjacentDay', () => {
  it('steps back and forward', () => {
    expect(adjacentDay(DAYS, '2026-12-03', -1)).toBe('2026-12-02');
    expect(adjacentDay(DAYS, '2026-12-03', 1)).toBe('2026-12-04');
  });

  it('stops at either end rather than wrapping', () => {
    expect(adjacentDay(DAYS, '2026-12-02', -1)).toBe(null);
    expect(adjacentDay(DAYS, '2026-12-04', 1)).toBe(null);
  });

  it('is null for a day not in the list', () => {
    expect(adjacentDay(DAYS, '2026-12-25', 1)).toBe(null);
  });
});

describe('dayChipParts', () => {
  it('names the weekday and day of month', () => {
    expect(dayChipParts('2026-12-02')).toEqual({
      weekday: 'Wed',
      day: '2',
      month: 'Dec',
    });
  });
});

describe('URL query', () => {
  it('round-trips a full view', () => {
    const view = {
      day: '2026-12-04',
      ageGroupId: 3,
      conferenceId: 12,
      group: 'HD · A',
      groupStage: 'round_of_16',
      league: 'Academy',
      stage: 'showcase',
      teamId: 88,
      clubId: 44,
    };
    const qs = tournamentQueryString(view);
    expect(qs).toContain('gstage=round_of_16');
    expect(qs.startsWith('?')).toBe(true);
    expect(readTournamentQuery(qs)).toEqual(view);
  });

  it('is empty for no selection', () => {
    expect(tournamentQueryString({})).toBe('');
  });

  it('drops malformed values instead of guessing', () => {
    expect(readTournamentQuery('?day=tomorrow&age=-1&conf=abc&group=')).toEqual(
      {
        day: null,
        ageGroupId: null,
        conferenceId: null,
        group: null,
        groupStage: null,
        league: null,
        stage: null,
        teamId: null,
        clubId: null,
      }
    );
  });

  it("reads one club's day (SB-1953)", () => {
    const qs = tournamentQueryString({ day: '2026-12-02', clubId: 44 });
    expect(qs).toBe('?day=2026-12-02&club=44');
    expect(readTournamentQuery(qs)).toMatchObject({
      day: '2026-12-02',
      clubId: 44,
    });
    expect(readTournamentQuery('?club=ifa').clubId).toBeNull();
  });

  it('reads gstage only with a group, and only a stage key', () => {
    // SB-1875: which stage's option of a shared group was picked.
    expect(readTournamentQuery('?group=A&gstage=final').groupStage).toBe(
      'final'
    );
    expect(readTournamentQuery('?gstage=final').groupStage).toBeNull();
    expect(
      readTournamentQuery('?group=A&gstage=Bad%20Key').groupStage
    ).toBeNull();
    expect(tournamentQueryString({ groupStage: 'final' })).toBe('');
  });
});

describe('venue time', () => {
  it('reads the zone off the state in the location', () => {
    expect(venueTimeZone({ location: 'Mesa, Arizona' })).toBe(
      'America/Phoenix'
    );
    expect(venueTimeZone({ location: 'Bradenton, FL' })).toBe(
      'America/New_York'
    );
  });

  it('prefers the API’s own zone, and is null when nothing says', () => {
    expect(
      venueTimeZone({ location: 'Mesa, Arizona', timezone: 'America/Denver' })
    ).toBe('America/Denver');
    expect(venueTimeZone({ location: 'Test Grounds' })).toBe(null);
    expect(venueTimeZone(null)).toBe(null);
  });

  it('formats a kickoff in the venue zone', () => {
    // 15:00 UTC is 8:00 AM in Arizona, which keeps MST all year.
    expect(formatKickoff('2026-12-02T15:00:00+00:00', 'America/Phoenix')).toBe(
      '8:00 AM'
    );
    expect(formatKickoff(null, 'America/Phoenix')).toBe('');
  });

  it('groups a day into kickoff slots, with unknown kickoffs last', () => {
    const m = (id, k) => ({ id, scheduled_kickoff: k });
    const slots = groupByTimeSlot(
      [
        m(3, null),
        m(2, '2026-12-02T17:00:00Z'),
        m(1, '2026-12-02T15:00:00Z'),
        m(4, '2026-12-02T15:00:00Z'),
      ],
      'America/Phoenix'
    );
    expect(slots.map(s => s.label)).toEqual(['8:00 AM', '10:00 AM', null]);
    expect(slots[0].matches.map(x => x.id)).toEqual([1, 4]);
    expect(slots[2].key).toBe('tbd');
  });
});

describe('conferenceDisplayName', () => {
  const all = [
    { id: 1, name: 'Northeast', league: 'Homegrown' },
    { id: 420, name: 'Northeast', league: 'Academy' },
    { id: 7, name: 'New England', league: 'Academy' },
  ];
  it('adds the league only when the name is shared', () => {
    expect(conferenceDisplayName(all[1], all)).toBe('Northeast (Academy)');
    expect(conferenceDisplayName(all[2], all)).toBe('New England');
    expect(conferenceDisplayName(null, all)).toBe('');
  });
});

describe('dateKeyInZone', () => {
  it('is the calendar date where the venue is', () => {
    const at = new Date('2026-12-03T05:00:00Z');
    expect(dateKeyInZone('America/Phoenix', at)).toBe('2026-12-02');
    expect(dateKeyInZone('America/New_York', at)).toBe('2026-12-03');
    expect(dateKeyInZone(null, at)).toBe(null);
  });
});

describe('league and stage (SB-1870)', () => {
  const GROUPS = [
    { key: 'AD · A', division: 'AD', label: 'A' },
    { key: 'HD · A', division: 'HD', label: 'A' },
  ];

  it('reads a league from the address bar in any case, else null', () => {
    expect(leagueFromParam('homegrown')).toBe('Homegrown');
    expect(leagueFromParam('ACADEMY')).toBe('Academy');
    expect(leagueFromParam('pro')).toBeNull();
    expect(leagueFromParam(null)).toBeNull();
    expect(readTournamentQuery('?league=nonsense').league).toBeNull();
  });

  it('badges the two leagues and nothing else', () => {
    expect(leagueBadge('Homegrown')).toBe('HG');
    expect(leagueBadge('Academy')).toBe('AD');
    expect(leagueBadge(null)).toBe('');
  });

  it('narrows groups to a league side only when the groups say their side', () => {
    expect(groupsForLeague(GROUPS, 'Academy').map(g => g.key)).toEqual([
      'AD · A',
    ]);
    expect(groupsForLeague(GROUPS, null)).toBe(GROUPS);
    const legacy = [{ key: 'Bracket A', division: null, label: 'Bracket A' }];
    expect(groupsForLeague(legacy, 'Academy')).toBe(legacy);
    expect(groupsForLeague(null, 'Academy')).toBeNull();
  });

  it('narrows groups to a stage by their stage, else by a namespaced label', () => {
    const staged = [
      { key: 'HD · A', division: 'HD', stage: 'showcase' },
      { key: 'GA · 1', division: 'GA', stage: 'ga_cup' },
    ];
    expect(
      groupsForStage(staged, { key: 'ga_cup', label: 'GA Cup' }).map(g => g.key)
    ).toEqual(['GA · 1']);
    expect(
      groupsForStage(GROUPS, { key: 'ad_cup', label: 'AD · Cup' }).map(
        g => g.key
      )
    ).toEqual(['AD · A']);
    // A stage that says nothing about its groups leaves them alone.
    expect(groupsForStage(GROUPS, { key: 'showcase', label: 'Showcase' })).toBe(
      GROUPS
    );
  });

  it('a conference outranks the league toggle', () => {
    const out = offeredGroupsFor({
      groups: GROUPS,
      conference: { id: 1, league: 'Homegrown' },
      league: 'Academy',
    });
    expect(out.map(g => g.key)).toEqual(['HD · A']);
  });
});

describe('groups under competition stages (SB-1873)', () => {
  const STAGED = [
    {
      key: 'GA Cup Qualifier · Group A',
      division: 'GA Cup Qualifier',
      label: 'Group A',
      stage: 'ga_cup_qualifier',
    },
    { key: 'HD · A', division: 'HD', label: 'A', stage: 'group_stage' },
    {
      key: 'Showcase · Group 2',
      division: 'Showcase',
      label: 'Group 2',
      stage: 'showcase',
    },
    {
      key: 'Showcase · Group 10',
      division: 'Showcase',
      label: 'Group 10',
      stage: 'showcase',
    },
  ];
  const keys = out => out.map(g => g.key);

  it('the showcase stage offers its own groups, in the order sent', () => {
    expect(
      keys(
        offeredGroupsFor({
          groups: STAGED,
          stage: { key: 'showcase', label: 'Showcase' },
        })
      )
    ).toEqual(['Showcase · Group 2', 'Showcase · Group 10']);
  });

  it('a competition stage offers its groups, the group stage only its own', () => {
    expect(
      keys(
        offeredGroupsFor({
          groups: STAGED,
          stage: { key: 'ga_cup_qualifier', label: 'GA Cup Qualifier' },
        })
      )
    ).toEqual(['GA Cup Qualifier · Group A']);
    expect(
      keys(
        offeredGroupsFor({
          groups: STAGED,
          stage: { key: 'group_stage', label: 'Group Stage' },
        })
      )
    ).toEqual(['HD · A']);
  });

  it('a knockout stage offers no groups', () => {
    expect(
      offeredGroupsFor({
        groups: STAGED,
        stage: { key: 'final', label: 'Final' },
      })
    ).toEqual([]);
  });

  it('no stage offers every group', () => {
    expect(offeredGroupsFor({ groups: STAGED })).toBe(STAGED);
  });

  it('groups that do not say their stage are still group-stage pools only', () => {
    const legacy = [{ key: 'HD · A', division: 'HD', label: 'A' }];
    expect(
      offeredGroupsFor({
        groups: legacy,
        stage: { key: 'showcase', label: 'Showcase' },
      })
    ).toEqual([]);
    expect(
      offeredGroupsFor({
        groups: legacy,
        stage: { key: 'group_stage', label: 'Group Stage' },
      })
    ).toEqual(legacy);
  });

  it('a league narrows only the group stage’s sides, never a competition’s groups', () => {
    const withSides = [
      ...STAGED,
      { key: 'AD · A', division: 'AD', label: 'A', stage: 'group_stage' },
    ];
    expect(keys(groupsForLeague(withSides, 'Homegrown'))).toEqual([
      'GA Cup Qualifier · Group A',
      'HD · A',
      'Showcase · Group 2',
      'Showcase · Group 10',
    ]);
    expect(
      keys(
        offeredGroupsFor({
          groups: withSides,
          league: 'Academy',
          stage: { key: 'showcase', label: 'Showcase' },
        })
      )
    ).toEqual(['Showcase · Group 2', 'Showcase · Group 10']);
    expect(
      keys(
        offeredGroupsFor({
          groups: withSides,
          conference: { id: 1, league: 'Homegrown' },
          stage: { key: 'group_stage', label: 'Group Stage' },
        })
      )
    ).toEqual(['HD · A']);
  });

  it('names a group without its competition only inside that competition’s stage', () => {
    const [ga, hd, showcase] = STAGED;
    expect(groupDisplayLabel(showcase, 'showcase')).toBe('Group 2');
    expect(groupDisplayLabel(ga, 'ga_cup_qualifier')).toBe('Group A');
    expect(groupDisplayLabel(showcase, null)).toBe('Showcase · Group 2');
    expect(groupDisplayLabel(showcase, 'ga_cup_qualifier')).toBe(
      'Showcase · Group 2'
    );
    // A division side is not the stage's name: it keeps its side.
    expect(groupDisplayLabel(hd, 'group_stage')).toBe('HD · A');
    expect(groupDisplayLabel({ key: 'Bracket A' }, 'showcase')).toBe(
      'Bracket A'
    );
    // SB-1875: a bracket with no namespace is still named by its short label.
    const bracket = {
      key: 'GA Cup Qualifier Bracket A',
      division: null,
      label: 'Bracket A',
      stage: 'ga_cup_qualifier',
    };
    expect(groupDisplayLabel(bracket, 'ga_cup_qualifier')).toBe('Bracket A');
    expect(groupDisplayLabel(bracket, null)).toBe('GA Cup Qualifier Bracket A');
  });
});

describe('sided groups off the group stage (SB-1875 review)', () => {
  const ROUND = [
    {
      key: 'HD · Bracket A',
      division: 'HD',
      label: 'HD · Bracket A',
      stage: 'round_of_16',
    },
    {
      key: 'AD · Bracket A',
      division: 'AD',
      label: 'AD · Bracket A',
      stage: 'round_of_16',
    },
    {
      key: 'Showcase · Group 1',
      division: 'Showcase',
      label: 'Group 1',
      stage: 'showcase',
    },
  ];

  it("a league narrows a side's brackets to its side, keeps a competition's groups", () => {
    expect(groupsForLeague(ROUND, 'Academy').map(g => g.key)).toEqual([
      'AD · Bracket A',
      'Showcase · Group 1',
    ]);
  });

  it("a side's bracket keeps its side inside its stage", () => {
    expect(groupDisplayLabel(ROUND[0], 'round_of_16')).toBe('HD · Bracket A');
    expect(groupDisplayLabel(ROUND[1], 'round_of_16')).toBe('AD · Bracket A');
  });
});

describe('remembered tournament view (SB-1905)', () => {
  const view = {
    day: '2026-12-03',
    ageGroupId: 3,
    conferenceId: 21,
    group: null,
    groupStage: null,
    league: 'Homegrown',
    stage: null,
    teamId: null,
  };

  it('hasTournamentView is false for an address with no view', () => {
    expect(hasTournamentView(readTournamentQuery(''))).toBe(false);
    expect(hasTournamentView({})).toBe(false);
    expect(hasTournamentView(readTournamentQuery('?age=3'))).toBe(true);
  });

  it('writes every field but the day, nulls included', () => {
    expect(tournamentViewToRemember(view, 9)).toEqual({
      v: 1,
      tournamentId: 9,
      ageGroupId: 3,
      conferenceId: 21,
      group: null,
      groupStage: null,
      league: 'Homegrown',
      stage: null,
      teamId: null,
    });
  });

  it('round-trips for the same tournament, never with a day', () => {
    const saved = { ...tournamentViewToRemember(view, 9), savedAt: 1 };
    // A club's day is never remembered: it reopens as the plain view.
    expect(rememberedTournamentView(saved, 9)).toEqual({
      ...view,
      day: null,
      clubId: null,
    });
  });

  it('is empty for another tournament, nothing saved, or an empty view', () => {
    expect(
      rememberedTournamentView(tournamentViewToRemember(view, 9), 8)
    ).toEqual({});
    expect(rememberedTournamentView(null, 9)).toEqual({});
    expect(
      rememberedTournamentView(tournamentViewToRemember({}, 9), 9)
    ).toEqual({});
  });

  it('drops values a link would not accept', () => {
    const saved = {
      tournamentId: 9,
      ageGroupId: -2,
      conferenceId: 'x',
      league: 'Pro',
      teamId: 77,
    };
    expect(rememberedTournamentView(saved, 9)).toMatchObject({
      ageGroupId: null,
      conferenceId: null,
      league: null,
      teamId: 77,
    });
  });
});
