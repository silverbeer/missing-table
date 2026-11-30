/**
 * scoutingCompare.js — the Scouting tab's head-to-head rows (SB-1906).
 */

import { describe, it, expect } from 'vitest';
import {
  compareRows,
  conferenceName,
  flexLine,
  leagueLine,
  scoutingSections,
  dossierLabels,
  otherLines,
} from '@/utils/scoutingCompare';

const line = over => ({
  kind: 'league',
  division: { id: 1, name: 'Northeast' },
  position: 7,
  table_size: 7,
  wins: 1,
  draws: 0,
  losses: 4,
  gf_per_game: 0.8,
  ga_per_game: 3.8,
  no_results: false,
  ...over,
});
const flex = over =>
  line({ kind: 'flex', division: { id: 2, name: 'New England' }, ...over });

describe('leagueLine / flexLine / otherLines', () => {
  it('finds the league table even when Flex comes first', () => {
    const pathway = line({ kind: 'pathway' });
    const d = { conferences: [flex(), pathway] };
    expect(leagueLine(d)).toBe(pathway);
    expect(flexLine(d)).toEqual(flex());
  });

  it('takes the Flex conference played most; the first on a tie', () => {
    const empire = flex({ division: { id: 5, name: 'Empire' }, played: 0 });
    const ne = flex({ division: { id: 2, name: 'New England' }, played: 6 });
    const turnpike = flex({ division: { id: 6, name: 'Turnpike' }, played: 3 });
    const d = { conferences: [line(), empire, ne, turnpike] };
    expect(flexLine(d)).toBe(ne);
    // Not in a block: the team's other Flex conferences.
    expect(otherLines(d)).toEqual([empire, turnpike]);
    const tie = flex({ division: { id: 7, name: 'Tie' }, played: 6 });
    expect(flexLine({ conferences: [ne, tie] })).toBe(ne);
  });

  it('is null with no such table, or no dossier', () => {
    expect(leagueLine({ conferences: [flex()] })).toBe(null);
    expect(flexLine({ conferences: [line()] })).toBe(null);
    expect(leagueLine(null)).toBe(null);
    expect(flexLine(null)).toBe(null);
    expect(otherLines(null)).toEqual([]);
  });
});

describe('scoutingSections (SB-1914)', () => {
  it('gives League and Flex the same block, League first', () => {
    const d = { conferences: [line(), flex()] };
    const sections = scoutingSections(d, d);
    expect(sections.map(s => s.key)).toEqual(['league', 'flex']);
    expect(sections[1].rows.map(r => r.key)).toEqual([
      'position',
      'record',
      'gf',
      'ga',
    ]);
  });

  it('keeps a block when only one team has that table, the other reading —', () => {
    const sections = scoutingSections(
      { conferences: [line(), flex()] },
      { conferences: [line()] }
    );
    const flexBlock = sections.find(s => s.key === 'flex');
    expect(flexBlock.away).toBe(null);
    expect(flexBlock.rows.every(r => r.away === '—')).toBe(true);
  });

  it('drops a block neither team has', () => {
    const d = { conferences: [line()] };
    expect(scoutingSections(d, d).map(s => s.key)).toEqual(['league']);
    expect(scoutingSections(null, null)).toEqual([]);
  });
});

describe('compareRows', () => {
  const nashville = line({
    position: 8,
    table_size: 8,
    wins: 0,
    draws: 2,
    losses: 5,
    gf_per_game: 1.3,
    ga_per_game: 3.7,
  });

  it('reads position, record and rates for both sides', () => {
    const rows = compareRows(line(), nashville);
    expect(rows.map(r => [r.key, r.home, r.away])).toEqual([
      ['position', '7th of 7', '8th of 8'],
      ['record', '1-0-4', '0-2-5'],
      ['gf', '0.8', '1.3'],
      ['ga', '3.8', '3.7'],
    ]);
  });

  it('more goals for is better, fewer against is better', () => {
    const rows = compareRows(line(), nashville);
    expect(rows.find(r => r.key === 'gf').better).toBe('away');
    expect(rows.find(r => r.key === 'ga').better).toBe('away');
    expect(rows.find(r => r.key === 'gf').bars).toEqual({
      home: 62,
      away: 100,
    });
  });

  it('never compares against an absent value, and never shows it as 0', () => {
    const rows = compareRows(line(), null);
    for (const r of rows) {
      expect(r.away).toBe('—');
      expect(r.better).toBe(null);
      expect(r.bars).toBe(null);
    }
  });

  it('a table with no results reads absent, not 0-0-0', () => {
    const empty = line({
      no_results: true,
      position: null,
      wins: null,
      draws: null,
      losses: null,
      gf_per_game: null,
      ga_per_game: null,
    });
    const rows = compareRows(empty, nashville);
    expect(rows.map(r => r.home)).toEqual(['—', '—', '—', '—']);
  });

  it('calls a tie neither side', () => {
    const same = line({ gf_per_game: 0.8 });
    expect(compareRows(line(), same).find(r => r.key === 'gf').better).toBe(
      null
    );
  });
});

describe('dossierLabels', () => {
  it('names a pro academy a year up, and a small sample', () => {
    expect(
      dossierLabels({
        flags: ['league_age_up', 'low_sample'],
        context: { season_age_group: { name: 'U16' } },
      })
    ).toEqual(['Pro academy · league at U16', 'Small sample']);
  });

  it('is empty with no flags', () => {
    expect(dossierLabels({ flags: [] })).toEqual([]);
    expect(dossierLabels(null)).toEqual([]);
  });
});

describe('conferenceName', () => {
  it('drops the league it already sits under', () => {
    expect(
      conferenceName(
        line({
          kind: 'pathway',
          division: { id: 3, name: 'Northeast (Pro Player Pathway)' },
        })
      )
    ).toBe('Northeast');
  });

  it('keeps any other name whole', () => {
    expect(conferenceName(flex())).toBe('New England');
    expect(
      conferenceName(line({ division: { id: 4, name: 'Southwest (North)' } }))
    ).toBe('Southwest (North)');
  });
});
