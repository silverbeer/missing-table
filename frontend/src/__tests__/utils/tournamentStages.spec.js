/**
 * tournamentStages — showcase, placement finals and consolation sections
 * (SB-1749).
 */

import { describe, it, expect } from 'vitest';
import {
  STAGE_ROUNDS,
  STAGE_ROUND_SECTIONS,
  buildStageSections,
  competitionSections,
  LEGACY_SIDE_WORDS,
  competitionStageKey,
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

describe('matchStage — the stage the chips call a match (SB-1873, SB-1875)', () => {
  it('reads the stage the API sends', () => {
    expect(
      matchStage({
        tournament_round: 'round_of_16',
        tournament_group: 'AD · Cup Bracket A',
        stage_key: 'ad_cup',
        stage_label: 'AD Cup',
        stage_group: 'Bracket A',
        stage_competition: true,
      })
    ).toEqual({
      key: 'ad_cup',
      label: 'AD Cup',
      group: 'Bracket A',
      competition: true,
    });
  });

  // The same cases as backend/tests/unit/test_tournament_fest_stages.py.
  it.each([
    [
      'group_stage',
      'GA Cup Qualifier · Group A',
      'ga_cup_qualifier',
      'GA Cup Qualifier',
      'Group A',
      true,
    ],
    [
      'group_stage',
      'Showcase · Group 17',
      'showcase',
      'Showcase',
      'Group 17',
      true,
    ],
    ['group_stage', 'Showcase · ', 'showcase', 'Showcase', 'Showcase · ', true],
    [
      'group_stage',
      'Final · Group A',
      'final_groups',
      'Final',
      'Group A',
      true,
    ],
    ['group_stage', 'None · Group A', 'none_groups', 'None', 'Group A', true],
    [
      'group_stage',
      '2026 Cup · Group A',
      'group_stage',
      'Group Stage',
      'Group A',
      false,
    ],
    ['group_stage', 'HD · A', 'group_stage', 'Group Stage', 'A', false],
    ['group_stage', 'AD · 12', 'group_stage', 'Group Stage', '12', false],
    [
      'group_stage',
      'Bracket A',
      'group_stage',
      'Group Stage',
      'Bracket A',
      false,
    ],
    ['group_stage', 'Pool A', 'group_stage', 'Group Stage', 'Pool A', false],
    [
      'group_stage',
      'Group A1',
      'group_stage',
      'Group Stage',
      'Group A1',
      false,
    ],
    [
      'group_stage',
      'Flight 1',
      'group_stage',
      'Group Stage',
      'Flight 1',
      false,
    ],
    ['group_stage', 'group a', 'group_stage', 'Group Stage', 'group a', false],
    [
      'group_stage',
      'BU13 AD - A',
      'group_stage',
      'Group Stage',
      'BU13 AD - A',
      false,
    ],
    [
      'group_stage',
      'MLS Next',
      'group_stage',
      'Group Stage',
      'MLS Next',
      false,
    ],
    ['group_stage', '  ', 'group_stage', 'Group Stage', null, false],
    [
      'round_of_16',
      'GA Cup Qualifier Bracket A',
      'ga_cup_qualifier',
      'GA Cup Qualifier',
      'Bracket A',
      true,
    ],
    [
      'placement_final',
      'GA Cup Qualifier',
      'ga_cup_qualifier',
      'GA Cup Qualifier',
      null,
      true,
    ],
    [
      'round_of_16',
      'AD · Cup Bracket A',
      'ad_cup',
      'AD Cup',
      'Bracket A',
      true,
    ],
    ['final', 'AD · Cup Bracket B', 'ad_cup', 'AD Cup', 'Bracket B', true],
    [
      'showcase',
      'AD · Cup Showcase',
      'ad_cup_showcase',
      'AD Cup Showcase',
      null,
      true,
    ],
    [
      'showcase',
      'GA Cup Showcase Bracket A',
      'ga_cup_showcase',
      'GA Cup Showcase',
      'Bracket A',
      true,
    ],
    [
      'showcase',
      'Best of East/West',
      'best_of_east_west',
      'Best of East/West',
      null,
      true,
    ],
    ['showcase', 'Showcase H2H', 'showcase_h2h', 'Showcase H2H', null, true],
    [
      'consolation',
      'Showcase Consolation',
      'showcase_consolation',
      'Showcase Consolation',
      null,
      true,
    ],
    [
      'showcase',
      'Pro Player Pathway',
      'pro_player_pathway',
      'Pro Player Pathway',
      null,
      true,
    ],
    ['semifinal', 'Championship', 'championship', 'Championship', null, true],
    ['semifinal', 'Final', 'final_groups', 'Final', null, true],
    ['showcase', 'Fest - Showcase', 'showcase', 'Showcase', null, false],
    ['final', 'Final', 'final', 'Final', null, false],
    ['final', 'Bracket A', 'final', 'Final', 'Bracket A', false],
    [
      'round_of_16',
      'HD · Bracket A',
      'round_of_16',
      'Round of 16',
      'HD · Bracket A',
      false,
    ],
    ['round_of_16', 'AD · A', 'round_of_16', 'Round of 16', 'AD · A', false],
    ['final', 'Final · Group A', 'final', 'Final', 'Final · Group A', false],
    ['final', null, 'final', 'Final', null, false],
    // SB-1749 legacy side labels stay in their round.
    ['showcase', 'HD · Showcase', 'showcase', 'Showcase', null, false],
    ['showcase', 'AD · Showcase', 'showcase', 'Showcase', null, false],
    [
      'placement_final',
      'HD · Group Play',
      'placement_final',
      'Placement Final',
      null,
      false,
    ],
    [
      'consolation',
      'HD · Group Play',
      'consolation',
      'Consolation',
      null,
      false,
    ],
  ])(
    'works it out for a row without it: %s / %s',
    (round, group, key, label, sub, competition) => {
      expect(matchStage(m(1, round, group))).toEqual({
        key,
        label,
        group: sub,
        competition,
      });
    }
  );

  it('has no stage without a round', () => {
    for (const round of [null, '', '  ']) {
      expect(matchStage(m(1, round, 'Showcase · Group 1')).key).toBeNull();
    }
  });

  it('pins the legacy side words', () => {
    expect([...LEGACY_SIDE_WORDS].sort()).toEqual([
      'Bracket',
      'Group',
      'Showcase',
    ]);
  });

  it('only "Group X" / "Bracket X" are a group inside the stage', () => {
    expect(matchStage(m(1, 'final', 'Bracket Finals')).key).toBe(
      'bracket_finals'
    );
    expect(matchStage(m(1, 'final', 'Cup Group Play')).group).toBeNull();
  });

  it('mirrors the backend slug rule', () => {
    expect(competitionStageKey('U-17 Cup / Pro')).toBe('u_17_cup_pro');
    expect(competitionStageKey('1st Cup')).toBeNull();
    expect(competitionStageKey('None')).toBe('none_groups');
    expect(competitionStageKey('Group Stage')).toBe('group_stage_groups');
  });
});

describe('competitionSections — by stage, round and bracket (SB-1875)', () => {
  const titles = out => out.sections.map(x => x.title);

  it('a stage on several rounds is in round order, brackets inside a round', () => {
    const out = competitionSections([
      m(1, 'placement_final', 'GA Cup Qualifier'),
      m(2, 'round_of_16', 'GA Cup Qualifier Bracket B'),
      m(3, 'round_of_16', 'GA Cup Qualifier Bracket A'),
      m(4, 'group_stage', 'GA Cup Qualifier · Group B'),
      m(5, 'group_stage', 'GA Cup Qualifier · Group A'),
    ]);
    expect(titles(out)).toEqual([
      'GA Cup Qualifier — Group Stage',
      'GA Cup Qualifier — Round of 16 · Bracket A',
      'GA Cup Qualifier — Round of 16 · Bracket B',
      'GA Cup Qualifier — Placement Final',
    ]);
    expect(out.sections[0].matches.map(x => x.id)).toEqual([4, 5]);
    expect(out.sections[0].showGroupChip).toBe(true);
    expect(out.sections[1].showGroupChip).toBe(false);
    expect(out.sections[1].shortTitle).toBe(
      'GA Cup Qualifier — R16 · Bracket A'
    );
    expect(out.sections[0].shortTitle).toBeNull();
    expect(out.rest).toEqual([]);
  });

  it('brackets sort naturally', () => {
    const out = competitionSections([
      m(1, 'showcase', 'GA Cup Showcase Bracket 10'),
      m(2, 'showcase', 'GA Cup Showcase Bracket 2'),
    ]);
    expect(titles(out)).toEqual([
      'GA Cup Showcase · Bracket 2',
      'GA Cup Showcase · Bracket 10',
    ]);
  });

  it('stages by the earliest round they play, then by label', () => {
    const out = competitionSections([
      m(1, 'showcase', 'Pro Player Pathway'),
      m(2, 'round_of_16', 'AD · Cup Bracket A'),
      m(3, 'group_stage', 'Showcase · Group 1'),
      m(4, 'showcase', 'Best of East/West'),
    ]);
    expect(titles(out)).toEqual([
      'Showcase',
      'AD Cup — Round of 16 · Bracket A',
      'Best of East/West',
      'Pro Player Pathway',
    ]);
  });

  it('the Showcase is one section, its legacy rows folded in', () => {
    const out = competitionSections([
      m(1, 'showcase', 'HD · Showcase'),
      m(2, 'group_stage', 'Showcase · Group 17'),
      m(3, 'showcase', 'Fest - Showcase'),
      m(4, 'group_stage', 'Showcase · Group 2'),
    ]);
    expect(titles(out)).toEqual(['Showcase']);
    expect(out.sections[0].matches.map(x => x.id)).toEqual([1, 2, 3, 4]);
    expect(out.sections[0].showGroupChip).toBe(true);
    expect(out.rest).toEqual([]);
  });

  it('legacy Showcase rows alone keep their own sections', () => {
    const rows = [
      m(1, 'showcase', 'HD · Showcase'),
      m(2, 'showcase', 'Fest - Showcase'),
    ];
    const out = competitionSections(rows);
    expect(out.sections).toEqual([]);
    expect(out.rest).toEqual(rows);
  });

  it('leaves round stages to the round sections', () => {
    const rows = [
      m(1, 'group_stage', 'HD · A'),
      m(2, 'showcase', 'HD · Showcase'),
      m(3, 'final', null),
      m(4, null, null),
    ];
    const out = competitionSections(rows);
    expect(out.sections).toEqual([]);
    expect(out.rest).toEqual(rows);
  });
});
