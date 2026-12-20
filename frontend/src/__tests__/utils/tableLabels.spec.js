import { describe, expect, it } from 'vitest';
import {
  competitionChipsFor,
  coverageText,
  defaultMatchTypeFor,
  emptyTableText,
  shootoutText,
} from '@/utils/tableLabels';

const league = {
  id: 1,
  name: 'League',
  counts_for_qualification: true,
  in_division: 30,
};
const flex = {
  id: 9,
  name: 'Flex',
  counts_for_qualification: true,
  in_division: 0,
};
const cup = { id: 4, name: 'Tournament', has_standings: false };

describe('competitionChipsFor', () => {
  it('a chip per competition with a table, and the combined one when it combines', () => {
    expect(competitionChipsFor([league, flex, cup]).map(c => c.key)).toEqual([
      '1',
      '9',
      'qualifying',
    ]);
  });

  it('no combined chip when it would restate one', () => {
    expect(competitionChipsFor([league]).map(c => c.key)).toEqual(['1']);
  });

  it('keeps a competition from an API that predates has_standings', () => {
    expect(competitionChipsFor([{ id: 7, name: 'Old' }])).toHaveLength(1);
    expect(competitionChipsFor(null)).toEqual([]);
  });
});

describe('defaultMatchTypeFor', () => {
  it("opens on the division's own competition, else the first, else League", () => {
    expect(defaultMatchTypeFor([flex, league])).toBe('League');
    expect(defaultMatchTypeFor([flex])).toBe('Flex');
    expect(defaultMatchTypeFor([])).toBe('League');
  });
});

describe('notes under the table', () => {
  it('says why a table counts shootout points, and nothing when none do', () => {
    expect(shootoutText(['Flex'])).toMatch(/^Flex: a match level/);
    expect(shootoutText([])).toBe('');
  });

  it('a combined view says what each competition contributed, zero included', () => {
    expect(
      coverageText({
        competitions: ['League', 'Flex'],
        counted_by_competition: { League: 3, Flex: 0 },
        matches_vs_outside_table: 1,
        teams_outside_table: 1,
      })
    ).toBe(
      'League + Flex combined — League 3 played · Flex 0 played; includes 1 match against 1 team outside this table. A record, not a standing.'
    );
    expect(
      coverageText({ competitions: ['League'], matches_vs_outside_table: 0 })
    ).toBe('');
    expect(coverageText(null)).toBe('');
  });

  it('an empty table says whether fixtures exist', () => {
    expect(emptyTableText({ fixtures: 1 })).toBe(
      '1 fixture scheduled, none played yet.'
    );
    expect(emptyTableText({ fixtures: 0 })).toBe(
      'No fixtures for this selection.'
    );
    expect(emptyTableText(null)).toBe('No fixtures for this selection.');
  });
});
