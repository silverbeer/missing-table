import { describe, it, expect } from 'vitest';
import {
  pickAgeGroupId,
  picksForView,
  pickStage,
} from '@/utils/tournamentMotd';

const TODAY = '2026-12-04';
const TOMORROW = '2026-12-05';
const U15 = 2;
const U16 = 3;
const U17 = 4;

const pick = (matchId, ageGroupId, date = TODAY, over = {}) => ({
  tournament_id: 12,
  match_date: date,
  age_group_id: ageGroupId,
  match: { id: matchId, age_group_id: ageGroupId },
  ...over,
});

const ids = picks => picks.map(p => p.match.id);

describe('pickAgeGroupId', () => {
  it("reads the pick's own age group first", () => {
    expect(pickAgeGroupId(pick(501, U15))).toBe(U15);
  });

  it("falls back to the match's age group for a pick without one", () => {
    expect(pickAgeGroupId({ match: { id: 1, age_group_id: U16 } })).toBe(U16);
    expect(pickAgeGroupId({ match: { id: 1, age_group: { id: U17 } } })).toBe(
      U17
    );
  });

  it('is null when nothing says which age group', () => {
    expect(pickAgeGroupId({ match: { id: 1 } })).toBe(null);
    expect(pickAgeGroupId(null)).toBe(null);
  });
});

describe('picksForView', () => {
  const BOTH = [pick(501, U15), pick(601, U16)];

  it('shows only the viewed age group when two are picked the same day', () => {
    expect(ids(picksForView(BOTH, { day: TODAY, ageGroupId: U15 }))).toEqual([
      501,
    ]);
    expect(ids(picksForView(BOTH, { day: TODAY, ageGroupId: U16 }))).toEqual([
      601,
    ]);
  });

  it("shows nothing for an age group with no pick, not another age's pick", () => {
    expect(picksForView(BOTH, { day: TODAY, ageGroupId: U17 })).toEqual([]);
  });

  it("matches a legacy pick without age_group_id by its match's age group", () => {
    const legacyFlat = {
      match_date: TODAY,
      match: { id: 701, age_group_id: U16 },
    };
    const legacyNested = {
      match_date: TODAY,
      match: { id: 702, age_group: { id: U15, name: 'U15' } },
    };
    const picks = [legacyNested, legacyFlat];
    expect(ids(picksForView(picks, { day: TODAY, ageGroupId: U16 }))).toEqual([
      701,
    ]);
    expect(ids(picksForView(picks, { day: TODAY, ageGroupId: U15 }))).toEqual([
      702,
    ]);
    expect(picksForView(picks, { day: TODAY, ageGroupId: U17 })).toEqual([]);
  });

  it("shows every pick for today under All Ages, in the API's order", () => {
    const picks = [pick(501, U15), pick(601, U16), pick(701, U17)];
    expect(ids(picksForView(picks, { day: TODAY, ageGroupId: null }))).toEqual([
      501, 601, 701,
    ]);
    // No age group named at all is All Ages too.
    expect(ids(picksForView(picks, { day: TODAY }))).toEqual([501, 601, 701]);
  });

  it('ignores a pick for another day', () => {
    const picks = [pick(501, U15, TOMORROW), pick(601, U16)];
    expect(picksForView(picks, { day: TODAY, ageGroupId: U15 })).toEqual([]);
    expect(ids(picksForView(picks, { day: TODAY, ageGroupId: null }))).toEqual([
      601,
    ]);
  });

  // SB-1929: the day viewed, not only today.
  it('shows the picks for the day being viewed', () => {
    const picks = [pick(501, U15, TOMORROW), pick(601, U16)];
    expect(
      ids(picksForView(picks, { day: TOMORROW, ageGroupId: U15 }))
    ).toEqual([501]);
    expect(ids(picksForView(picks, { day: TOMORROW }))).toEqual([501]);
    expect(picksForView(picks, { day: TOMORROW, ageGroupId: U16 })).toEqual([]);
  });

  it('compares the day, not the timestamp', () => {
    const picks = [pick(501, U15, `${TODAY}T00:00:00+00:00`)];
    expect(ids(picksForView(picks, { day: TODAY, ageGroupId: U15 }))).toEqual([
      501,
    ]);
  });

  it('shows the one pick of a single-age tournament, viewed either way', () => {
    const picks = [pick(401, U15, '2026-12-03'), pick(501, U15)];
    expect(ids(picksForView(picks, { day: TODAY, ageGroupId: null }))).toEqual([
      501,
    ]);
    expect(ids(picksForView(picks, { day: TODAY, ageGroupId: U15 }))).toEqual([
      501,
    ]);
  });

  it('is empty for no picks, a non-list, or no day', () => {
    expect(picksForView([], { day: TODAY, ageGroupId: U15 })).toEqual([]);
    expect(picksForView(null, { day: TODAY })).toEqual([]);
    expect(picksForView(BOTH, {})).toEqual([]);
    expect(picksForView(BOTH)).toEqual([]);
  });
});

// SB-1927: a Fest day plays several competitions inside one age group.
describe('picksForView by stage', () => {
  const SHOWCASE = pick(701, U16, TODAY, { stage: 'fest_showcase' });
  const AD_CUP = pick(702, U16, TODAY, { stage: 'ad_cup' });
  const U15_AD_CUP = pick(703, U15, TODAY, { stage: 'ad_cup' });
  const DAY = [U15_AD_CUP, SHOWCASE, AD_CUP];

  it('shows every stage picked for the age group when no Stage chip is selected', () => {
    expect(ids(picksForView(DAY, { day: TODAY, ageGroupId: U16 }))).toEqual([
      701, 702,
    ]);
  });

  it("shows only the selected stage's pick, never another stage's", () => {
    expect(
      ids(picksForView(DAY, { day: TODAY, ageGroupId: U16, stage: 'ad_cup' }))
    ).toEqual([702]);
    expect(
      picksForView(DAY, {
        day: TODAY,
        ageGroupId: U16,
        stage: 'ga_cup_qualifier',
      })
    ).toEqual([]);
  });

  it('a stage under All Ages shows that stage in every age group', () => {
    expect(ids(picksForView(DAY, { day: TODAY, stage: 'ad_cup' }))).toEqual([
      703, 702,
    ]);
  });

  it("a pick with no stage matches the 'no round' selection ('')", () => {
    const plain = pick(501, U15);
    expect(ids(picksForView([plain], { day: TODAY, stage: '' }))).toEqual([
      501,
    ]);
  });
});

describe('pickStage', () => {
  it("reads the pick's own stage, then its match's, else ''", () => {
    expect(pickStage({ stage: 'ad_cup' })).toBe('ad_cup');
    expect(pickStage({ match: { stage_key: 'showcase' } })).toBe('showcase');
    expect(pickStage({ match: {} })).toBe('');
  });
});
