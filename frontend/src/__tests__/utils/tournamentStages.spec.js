/**
 * tournamentStages — showcase, placement finals and consolation sections
 * (SB-1749).
 */

import { describe, it, expect } from 'vitest';
import {
  STAGE_ROUNDS,
  STAGE_ROUND_SECTIONS,
  buildShowcaseSections,
  buildStageSections,
  competitionStageKey,
  groupCompetition,
  groupStageSections,
  matchStage,
  stageSectionTitle,
} from '@/utils/tournamentStages';
import {
  BRACKET_ROUNDS,
  KNOCKOUT_ROUNDS,
  TOURNAMENT_ROUNDS,
} from '@/utils/tournamentRounds';

const m = (id, round, group) => ({
  id,
  tournament_round: round,
  tournament_group: group,
});

const SHOWCASE = STAGE_ROUND_SECTIONS.find(s => s.round === 'showcase');
const PLACEMENT = STAGE_ROUND_SECTIONS.find(s => s.round === 'placement_final');

describe('stage rounds', () => {
  it('are the three Fest rounds, all real round keys', () => {
    expect([...STAGE_ROUNDS].sort()).toEqual([
      'consolation',
      'placement_final',
      'showcase',
    ]);
    for (const round of STAGE_ROUNDS) {
      expect(TOURNAMENT_ROUNDS[round]).toBeTruthy();
    }
  });

  it('none is a knockout or bracket round', () => {
    for (const round of STAGE_ROUNDS) {
      expect(KNOCKOUT_ROUNDS.has(round)).toBe(false);
      expect(BRACKET_ROUNDS.has(round)).toBe(false);
    }
  });
});

describe('stageSectionTitle', () => {
  it('uses the round title when there is no stage label', () => {
    expect(stageSectionTitle('Showcase', null)).toBe('Showcase');
    expect(stageSectionTitle('Showcase', '  ')).toBe('Showcase');
  });

  it('lets a label that already names the round stand alone', () => {
    expect(stageSectionTitle('Showcase', 'HD · Showcase')).toBe(
      'HD · Showcase'
    );
  });

  it('leads with the round when the label does not name it', () => {
    expect(stageSectionTitle('Placement Finals', 'HD · Group Play')).toBe(
      'Placement Finals — HD · Group Play'
    );
    expect(stageSectionTitle('Consolation', 'GA Cup Qualifier')).toBe(
      'Consolation — GA Cup Qualifier'
    );
  });
});

describe('buildStageSections', () => {
  it('is empty when the round has no matches', () => {
    expect(
      buildStageSections([m(1, 'group_stage', 'HD · A')], SHOWCASE)
    ).toEqual([]);
    expect(buildStageSections([], SHOWCASE)).toEqual([]);
    expect(buildStageSections(null, SHOWCASE)).toEqual([]);
  });

  it('makes one section per stage label, in label order', () => {
    const sections = buildStageSections(
      [
        m(1, 'showcase', 'HD · Showcase'),
        m(2, 'showcase', 'AD · Showcase'),
        m(3, 'showcase', 'HD · Showcase'),
        m(4, 'group_stage', 'HD · A'),
      ],
      SHOWCASE
    );
    expect(sections.map(s => s.title)).toEqual([
      'AD · Showcase',
      'HD · Showcase',
    ]);
    expect(sections[1].matches.map(x => x.id)).toEqual([1, 3]);
    expect(new Set(sections.map(s => s.key)).size).toBe(2);
  });

  it('puts matches with no label last, under the round title', () => {
    const sections = buildStageSections(
      [
        m(1, 'placement_final', null),
        m(2, 'placement_final', 'HD · Group Play'),
      ],
      PLACEMENT
    );
    expect(sections.map(s => s.title)).toEqual([
      'Placement Finals — HD · Group Play',
      'Placement Finals',
    ]);
  });
});

describe('matchStage — the stage the chips call a match (SB-1873)', () => {
  it('reads the stage the API sends', () => {
    expect(
      matchStage({
        tournament_round: 'group_stage',
        tournament_group: 'Showcase · Group 17',
        stage_key: 'showcase',
        stage_label: 'Showcase',
      })
    ).toEqual({ key: 'showcase', label: 'Showcase' });
    expect(matchStage({ tournament_round: null, stage_key: null })).toEqual({
      key: null,
      label: null,
    });
  });

  it.each([
    ['group_stage', 'Showcase · Group 17', 'showcase', 'Showcase'],
    [
      'group_stage',
      'GA Cup Qualifier · Group A',
      'ga_cup_qualifier',
      'GA Cup Qualifier',
    ],
    ['group_stage', 'HD · A', 'group_stage', 'Group Stage'],
    ['group_stage', 'Bracket A', 'group_stage', 'Group Stage'],
    ['group_stage', null, 'group_stage', 'Group Stage'],
    ['group_stage', 'Showcase · ', 'showcase', 'Showcase'],
    ['group_stage', 'Final · Group A', 'final_groups', 'Final'],
    ['showcase', 'Fest - Showcase', 'showcase', 'Showcase'],
    ['round_of_16', 'GA Cup Qualifier · Group A', 'round_of_16', 'Round of 16'],
  ])(
    'works it out for a row without it: %s / %s',
    (round, group, key, label) => {
      expect(matchStage(m(1, round, group))).toEqual({ key, label });
    }
  );

  it('has no stage without a round', () => {
    expect(matchStage(m(1, null, 'Showcase · Group 1'))).toEqual({
      key: null,
      label: null,
    });
  });

  it('mirrors the backend slug rule', () => {
    expect(groupCompetition('  Showcase · Group 17')).toBe('Showcase');
    expect(groupCompetition('AD · B')).toBeNull();
    expect(competitionStageKey('U-17 Cup / Pro')).toBe('u_17_cup_pro');
    expect(competitionStageKey('1st Cup')).toBeNull();
    expect(competitionStageKey('None')).toBe('none_groups');
    expect(competitionStageKey('Group Stage')).toBe('group_stage_groups');
  });
});

describe('sections by stage (SB-1873)', () => {
  it('splits the group stage from competition stages, Showcase left to its round', () => {
    const rows = [
      m(1, 'group_stage', 'HD · A'),
      m(2, 'group_stage', 'GA Cup Qualifier · Group A'),
      m(3, 'group_stage', 'Showcase · Group 17'),
      m(4, 'showcase', 'Fest - Showcase'),
    ];
    const { plain, competitions } = groupStageSections(rows);
    expect(plain.map(x => x.id)).toEqual([1]);
    expect(
      competitions.map(c => [c.key, c.label, c.matches.map(x => x.id)])
    ).toEqual([['ga_cup_qualifier', 'GA Cup Qualifier', [2]]]);
  });

  it('mid re-send: two legacy rows and one re-sent row are one Showcase section', () => {
    const rows = [
      m(1, 'showcase', 'Fest - Showcase'),
      m(2, 'showcase', 'Fest - Showcase'),
      m(3, 'group_stage', 'Showcase · Group 17'),
    ];
    const sections = buildShowcaseSections(rows, SHOWCASE);
    expect(sections).toHaveLength(1);
    expect(sections[0].title).toBe('Showcase');
    expect(sections[0].matches.map(x => x.id)).toEqual([1, 2, 3]);
    expect(sections[0].groups).toBe(true);
  });

  it('legacy rows alone keep one section per stage label', () => {
    const rows = [
      m(1, 'showcase', 'HD · Showcase'),
      m(2, 'showcase', 'AD · Showcase'),
    ];
    expect(
      buildShowcaseSections(rows, SHOWCASE).map(x => [x.title, x.groups])
    ).toEqual([
      ['AD · Showcase', false],
      ['HD · Showcase', false],
    ]);
  });
});
