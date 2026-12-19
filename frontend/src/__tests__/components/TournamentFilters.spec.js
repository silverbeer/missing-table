/**
 * TournamentFilters.vue — Age Group and Group controls for a large
 * tournament (SB-1749).
 *
 * The Group control has three states and only one of them renders: a list
 * shows it; an empty list (this age has no groups) and null (not known) both
 * hide it. A count is shown only when there is one — never "(0)" for unknown.
 */

import { describe, it, expect } from 'vitest';
import { nextTick } from 'vue';
import { mount } from '@vue/test-utils';
import TournamentFilters from '@/components/TournamentFilters.vue';

const AGES = [
  { id: 5, name: 'U13', matches: 412 },
  { id: 7, name: 'U15', matches: 380 },
];
const GROUPS = [
  { key: 'AD · A', division: 'AD', label: 'A', matches: 5 },
  { key: 'HD · A', division: 'HD', label: 'A', matches: 6 },
];

const mountWith = props =>
  mount(TournamentFilters, {
    props: { ageGroups: AGES, selectedAgeGroupId: 5, ...props },
  });

const ageSelect = w => w.find('[data-testid="tournament-age-group-select"]');
const groupSelect = w => w.find('[data-testid="tournament-group-select"]');

describe('TournamentFilters — Age Group', () => {
  it('lists every age group with its match count and no "all ages"', () => {
    const w = mountWith({ groups: [] });
    const options = ageSelect(w).findAll('option');
    expect(options.map(o => o.text())).toEqual(['U13 (412)', 'U15 (380)']);
    expect(ageSelect(w).element.value).toBe('5');
  });

  it('emits the chosen age group id as a number', async () => {
    const w = mountWith({ groups: [] });
    await ageSelect(w).setValue('7');
    expect(w.emitted('update:ageGroup')).toEqual([[7]]);
  });

  it('shows no number when the count is unknown', () => {
    const w = mountWith({
      ageGroups: [
        { id: 5, name: 'U13', matches: null },
        { id: 7, name: 'U15' },
      ],
      groups: null,
    });
    expect(
      ageSelect(w)
        .findAll('option')
        .map(o => o.text())
    ).toEqual(['U13', 'U15']);
    expect(w.text()).not.toContain('0');
  });

  it('shows a real zero when the server counted none', () => {
    const w = mountWith({
      ageGroups: [{ id: 5, name: 'U13', matches: 0 }],
      groups: [],
    });
    expect(ageSelect(w).find('option').text()).toBe('U13 (0)');
  });
});

describe('TournamentFilters — Group', () => {
  it('lists groups by their namespaced key', () => {
    const w = mountWith({ groups: GROUPS });
    expect(
      groupSelect(w)
        .findAll('option')
        .map(o => o.text())
    ).toEqual(['All groups', 'AD · A (5)', 'HD · A (6)']);
  });

  it('emits the group key, and null for "All groups"', async () => {
    const w = mountWith({ groups: GROUPS, selectedGroup: null });
    await groupSelect(w).setValue('HD · A');
    await groupSelect(w).setValue('');
    // The option goes with its key: it carries the round (SB-1875).
    expect(w.emitted('update:group')).toEqual([
      ['HD · A', GROUPS[1]],
      [null, null],
    ]);
  });

  it('reflects the selected group', () => {
    const w = mountWith({ groups: GROUPS, selectedGroup: 'AD · A' });
    expect(groupSelect(w).element.value).toBe('AD · A');
  });

  it('is hidden when the age group has no groups', () => {
    const w = mountWith({ groups: [] });
    expect(groupSelect(w).exists()).toBe(false);
    expect(w.find('label[for="tournament-group"]').exists()).toBe(false);
  });

  it('is hidden when the groups are unknown, without claiming there are none', () => {
    const w = mountWith({ groups: null });
    expect(groupSelect(w).exists()).toBe(false);
    expect(w.text().toLowerCase()).not.toContain('no groups');
  });

  it('shows a group without a count when it was not counted', () => {
    const w = mountWith({
      groups: [{ key: 'HD · A', division: 'HD', label: 'A', matches: null }],
    });
    expect(groupSelect(w).findAll('option')[1].text()).toBe('HD · A');
  });
});

// ── Conference, unplaced note and the phone toolbar (SB-1865) ──

const CONFERENCES = [
  { id: 21, name: 'Northeast', league: 'Homegrown', team_count: 14 },
  { id: 22, name: 'Mid-Atlantic', league: 'Homegrown', team_count: 1 },
  { id: 31, name: 'Northeast', league: 'Academy', team_count: 9 },
];
const confSelect = w => w.find('[data-testid="tournament-conference-select"]');
const unplacedNote = w => w.find('[data-testid="tournament-unplaced-note"]');

describe('TournamentFilters — Conference', () => {
  it('groups conferences by league, Homegrown first, with team counts', () => {
    const w = mountWith({ groups: [], conferences: CONFERENCES });
    const groups = confSelect(w).findAll('optgroup');
    expect(groups.map(g => g.attributes('label'))).toEqual([
      'Homegrown',
      'Academy',
    ]);
    expect(groups[0].findAll('option').map(o => o.text())).toEqual([
      'Mid-Atlantic (1 team)',
      'Northeast (14 teams)',
    ]);
    expect(confSelect(w).findAll('option')[0].text()).toBe('All conferences');
  });

  it('emits the conference id, and null for All conferences', async () => {
    const w = mountWith({ groups: [], conferences: CONFERENCES });
    await confSelect(w).setValue('21');
    await confSelect(w).setValue('');
    expect(w.emitted('update:conference')).toEqual([[21], [null]]);
  });

  it('hides the control when conferences are unknown or empty', () => {
    expect(confSelect(mountWith({ conferences: null })).exists()).toBe(false);
    expect(confSelect(mountWith({ conferences: [] })).exists()).toBe(false);
  });

  it('shows no count for a conference that was not counted', () => {
    const w = mountWith({
      conferences: [{ id: 21, name: 'Northeast', league: 'Homegrown' }],
    });
    expect(confSelect(w).findAll('option')[1].text()).toBe('Northeast');
  });
});

describe('TournamentFilters — control order (SB-1880)', () => {
  const STAGES = [
    { key: 'ga_cup_qualifier', label: 'GA Cup Qualifier', count: 14 },
  ];

  it('puts Group beside Age Group, and Conference after Stage, last', () => {
    const w = mountWith({
      groups: GROUPS,
      conferences: CONFERENCES,
      stages: STAGES,
    });
    const order = [
      'tournament-age-group-select',
      'tournament-group-select',
      'tournament-stage-filter',
      'tournament-conference-select',
    ];
    const html = w.html();
    const positions = order.map(id => html.indexOf(`data-testid="${id}"`));
    expect(positions.every(p => p >= 0)).toBe(true);
    expect([...positions].sort((a, b) => a - b)).toEqual(positions);
    // Age Group and Group share one row; Conference is not in it.
    const row = w.find('[data-testid="tournament-filters"]');
    expect(row.find('[data-testid="tournament-group-select"]').exists()).toBe(
      true
    );
    expect(
      row.find('[data-testid="tournament-conference-select"]').exists()
    ).toBe(false);
  });

  it('says what the Conference filter is for, tied to the control', () => {
    const w = mountWith({ groups: [], conferences: CONFERENCES });
    const hint = w.find('[data-testid="tournament-conference-hint"]');
    expect(hint.text()).toBe('Search matches for teams in your conference.');
    expect(confSelect(w).attributes('aria-describedby')).toBe(
      hint.attributes('id')
    );
  });

  it('shows no hint when there is no Conference control', () => {
    const w = mountWith({ groups: [], conferences: null });
    expect(w.find('[data-testid="tournament-conference-hint"]').exists()).toBe(
      false
    );
  });
});

describe('TournamentFilters — unplaced teams note', () => {
  const withUnplaced = (unplaced, selectedConferenceId = 21) =>
    mountWith({
      conferences: CONFERENCES,
      selectedConferenceId,
      unplaced,
    });

  it('says how many teams have no known conference', () => {
    const note = unplacedNote(withUnplaced({ count: 7, total: 120 }));
    expect(note.text()).toBe(
      '7 of 120 teams have no known conference; they appear under All conferences.'
    );
  });

  it('is hidden when every team is placed', () => {
    expect(unplacedNote(withUnplaced({ count: 0, total: 120 })).exists()).toBe(
      false
    );
  });

  it('is hidden when the count is unknown — never a 0 for a failed lookup', () => {
    const w = withUnplaced(null);
    expect(unplacedNote(w).exists()).toBe(false);
    expect(w.text()).not.toMatch(/\b0 of\b/);
  });

  it('is hidden under All conferences', () => {
    expect(
      unplacedNote(withUnplaced({ count: 7, total: 120 }, null)).exists()
    ).toBe(false);
  });
});

describe('TournamentFilters — phone toolbar', () => {
  it('shows the active conference and group as chips that clear on tap', async () => {
    const w = mountWith({
      groups: GROUPS,
      selectedGroup: 'HD · A',
      conferences: CONFERENCES,
      selectedConferenceId: 21,
    });
    const chips = w.findAll('[data-testid="active-filter-chip"]');
    expect(chips.map(c => c.attributes('data-kind'))).toEqual([
      'conference',
      'group',
    ]);
    expect(chips[0].attributes('aria-label')).toBe(
      'Clear conference filter: Northeast (Homegrown)'
    );
    await chips[0].trigger('click');
    await chips[1].trigger('click');
    expect(w.emitted('update:conference')).toEqual([[null]]);
    expect(w.emitted('update:group')).toEqual([[null]]);
  });

  it('opens the filter sheet and closes it with Done', async () => {
    const w = mountWith({ groups: [] });
    const open = w.find('[data-testid="tournament-filters-open"]');
    expect(open.attributes('aria-expanded')).toBe('false');
    await open.trigger('click');
    expect(open.attributes('aria-expanded')).toBe('true');
    // In <body>, out of the sticky bar, so the nav cannot cover it (SB-900).
    const sheet = () => document.body.querySelector('body > [role="dialog"]');
    expect(sheet()).not.toBeNull();
    sheet().querySelector('[data-testid="tournament-filters-done"]').click();
    await nextTick();
    expect(sheet()).toBeNull();
    expect(ageSelect(w).exists()).toBe(true);
    w.unmount();
  });

  it('counts the open day’s matches in the age options in day mode', () => {
    const w = mountWith({
      ageGroups: [
        { id: 5, name: 'U13', matches: 412, matches_on_date: 40 },
        { id: 7, name: 'U15', matches: 380, matches_on_date: null },
      ],
      dayMode: true,
    });
    expect(
      ageSelect(w)
        .findAll('option')
        .map(o => o.text())
    ).toEqual(['U13 (40)', 'U15']);
  });
});

describe('TournamentFilters — a conference narrows the groups (SB-1753)', () => {
  it('a Homegrown conference offers only HD groups, Academy only AD', () => {
    const hg = mountWith({
      groups: GROUPS,
      conferences: CONFERENCES,
      selectedConferenceId: 21,
    });
    expect(
      groupSelect(hg)
        .findAll('option')
        .map(o => o.element.value)
    ).toEqual(['', 'HD · A']);
    const ac = mountWith({
      groups: GROUPS,
      conferences: CONFERENCES,
      selectedConferenceId: 31,
    });
    expect(
      groupSelect(ac)
        .findAll('option')
        .map(o => o.element.value)
    ).toEqual(['', 'AD · A']);
  });

  it('offers every group when the groups do not say their side', () => {
    const w = mountWith({
      groups: [{ key: 'Bracket A', division: null, label: 'A', matches: 4 }],
      conferences: CONFERENCES,
      selectedConferenceId: 21,
    });
    expect(groupSelect(w).findAll('option')).toHaveLength(2);
  });
});

describe('TournamentFilters — conferences with no teams here', () => {
  const withEmpty = [
    ...CONFERENCES,
    {
      id: 294,
      name: 'Northeast (Pro Player Pathway)',
      league: 'Homegrown',
      team_count: 0,
    },
    { id: 50, name: 'Uncounted', league: 'Academy', team_count: null },
  ];
  const values = w =>
    confSelect(w)
      .findAll('option')
      .map(o => o.element.value);

  it('hides a conference counted at 0 teams, keeps an uncounted one without a number', () => {
    const w = mountWith({ conferences: withEmpty });
    expect(values(w)).not.toContain('294');
    expect(values(w)).toContain('50');
    expect(confSelect(w).text()).toContain('Uncounted');
    expect(confSelect(w).text()).not.toContain('0 teams');
  });

  it('keeps a 0-team conference that is already selected', () => {
    const w = mountWith({ conferences: withEmpty, selectedConferenceId: 294 });
    expect(values(w)).toContain('294');
    expect(confSelect(w).element.value).toBe('294');
  });
});

describe('TournamentFilters — league narrows conferences and groups (SB-1870)', () => {
  const CONFS = [
    { id: 21, name: 'Northeast', league: 'Homegrown', team_count: 14 },
    { id: 22, name: 'Florida', league: 'Homegrown', team_count: 9 },
    { id: 31, name: 'Northeast', league: 'Academy', team_count: 9 },
  ];
  const confSelect = w =>
    w.find('[data-testid="tournament-conference-select"]');

  it('lists only the chosen league’s conferences', () => {
    const w = mountWith({ conferences: CONFS, selectedLeague: 'Academy' });
    const ids = confSelect(w)
      .findAll('option')
      .map(o => o.attributes('value'));
    expect(ids).toEqual(['', '31']);
    expect(confSelect(w).findAll('optgroup')).toHaveLength(1);
  });

  it('lists both leagues under All', () => {
    const w = mountWith({ conferences: CONFS });
    expect(confSelect(w).findAll('optgroup')).toHaveLength(2);
  });

  it('narrows the groups to the league’s side', () => {
    const w = mountWith({ groups: GROUPS, selectedLeague: 'Homegrown' });
    expect(
      groupSelect(w)
        .findAll('option')
        .map(o => o.text())
    ).toEqual(['All groups', 'HD · A (6)']);
  });

  it('notes the unplaced teams appear only under All', () => {
    const w = mountWith({
      selectedLeague: 'Homegrown',
      unplaced: { count: 7, total: 120 },
    });
    expect(w.find('[data-testid="tournament-unplaced-note"]').text()).toContain(
      'they appear only under All.'
    );
  });
});

describe('TournamentFilters — Stage (SB-1870)', () => {
  const STAGES = [
    { key: 'showcase', label: 'Showcase', count: 120 },
    { key: 'ga_cup', label: 'GA Cup Qualifier', count: 30 },
  ];
  const chips = w => w.findAll('[data-testid="stage-chip"]');

  it('offers All stages plus each stage with its count', () => {
    const w = mountWith({ stages: STAGES });
    expect(chips(w).map(c => c.text())).toEqual([
      'All stages',
      'Showcase120',
      'GA Cup Qualifier30',
    ]);
    expect(chips(w)[0].attributes('aria-pressed')).toBe('true');
  });

  it('emits the stage key, and null for All stages', async () => {
    const w = mountWith({ stages: STAGES, selectedStage: 'showcase' });
    expect(chips(w)[1].attributes('aria-pressed')).toBe('true');
    await chips(w)[2].trigger('click');
    await chips(w)[0].trigger('click');
    expect(w.emitted('update:stage')).toEqual([['ga_cup'], [null]]);
  });

  it('says how many matches have no stage, never as a stage', () => {
    const w = mountWith({ stages: STAGES, unstagedCount: 284 });
    expect(w.find('[data-testid="tournament-unstaged-note"]').text()).toBe(
      "284 matches don't have a stage yet."
    );
    expect(chips(w).map(c => c.attributes('data-stage'))).toEqual([
      '',
      'showcase',
      'ga_cup',
    ]);
  });

  it('says no-stage matches are under All stages once a stage is chosen', () => {
    const w = mountWith({
      stages: STAGES,
      unstagedCount: 1,
      selectedStage: 'ga_cup',
    });
    expect(w.find('[data-testid="tournament-unstaged-note"]').text()).toBe(
      "1 match doesn't have a stage yet; it's under All stages."
    );
  });

  it('shows no note when every match has a stage or the count is unknown', () => {
    for (const unstagedCount of [0, null]) {
      const w = mountWith({ stages: STAGES, unstagedCount });
      expect(w.find('[data-testid="tournament-unstaged-note"]').exists()).toBe(
        false
      );
    }
  });

  it('hides the control when the server lists no stages', () => {
    for (const stages of [null, []]) {
      const w = mountWith({ stages, unstagedCount: 5 });
      expect(w.find('[data-testid="tournament-stage-filter"]').exists()).toBe(
        false
      );
    }
  });

  it('a chosen stage is a clearable chip in the phone toolbar', async () => {
    const w = mountWith({ stages: STAGES, selectedStage: 'ga_cup' });
    const chip = w.find(
      '[data-testid="active-filter-chip"][data-kind="stage"]'
    );
    expect(chip.text()).toContain('GA Cup Qualifier');
    await chip.trigger('click');
    expect(w.emitted('update:stage')).toEqual([[null]]);
  });

  it('hides the Group control for a stage other than the group stage', () => {
    const w = mountWith({
      stages: STAGES,
      selectedStage: 'showcase',
      groups: GROUPS,
    });
    expect(groupSelect(w).exists()).toBe(false);
  });

  it('keeps the groups for the group stage, narrowed to its own', () => {
    const w = mountWith({
      stages: [{ key: 'group_stage', label: 'Group stage', count: 9 }],
      selectedStage: 'group_stage',
      groups: [
        {
          key: 'HD · A',
          division: 'HD',
          label: 'A',
          matches: 6,
          stage: 'group_stage',
        },
        {
          key: 'HD · B',
          division: 'HD',
          label: 'B',
          matches: 3,
          stage: 'other',
        },
      ],
    });
    expect(
      groupSelect(w)
        .findAll('option')
        .map(o => o.text())
    ).toEqual(['All groups', 'HD · A (6)']);
  });
});

describe('TournamentFilters — groups under a competition stage (SB-1873)', () => {
  const STAGES = [
    { key: 'ga_cup_qualifier', label: 'GA Cup Qualifier', count: 30 },
    { key: 'showcase', label: 'Showcase', count: 120 },
  ];
  const STAGED = [
    {
      key: 'GA Cup Qualifier · Group A',
      division: 'GA Cup Qualifier',
      label: 'Group A',
      stage: 'ga_cup_qualifier',
      matches: 3,
    },
    {
      key: 'Showcase · Group 2',
      division: 'Showcase',
      label: 'Group 2',
      stage: 'showcase',
      matches: 4,
    },
    {
      key: 'Showcase · Group 10',
      division: 'Showcase',
      label: 'Group 10',
      stage: 'showcase',
      matches: 5,
    },
  ];
  const options = w =>
    groupSelect(w)
      .findAll('option')
      .map(o => o.text());

  it('the showcase stage offers Showcase groups, named without the competition', () => {
    const w = mountWith({
      groups: STAGED,
      stages: STAGES,
      selectedStage: 'showcase',
    });
    expect(options(w)).toEqual(['All groups', 'Group 2 (4)', 'Group 10 (5)']);
    expect(
      groupSelect(w)
        .findAll('option')
        .map(o => o.attributes('value'))
    ).toEqual(['', 'Showcase · Group 2', 'Showcase · Group 10']);
  });

  it('without a stage every group keeps its competition', () => {
    const w = mountWith({ groups: STAGED, stages: STAGES });
    expect(options(w)).toEqual([
      'All groups',
      'GA Cup Qualifier · Group A (3)',
      'Showcase · Group 2 (4)',
      'Showcase · Group 10 (5)',
    ]);
  });

  it('the group chip names the group as the control does', () => {
    const w = mountWith({
      groups: STAGED,
      stages: STAGES,
      selectedStage: 'showcase',
      selectedGroup: 'Showcase · Group 10',
    });
    const chip = w.find(
      '[data-testid="active-filter-chip"][data-kind="group"]'
    );
    expect(chip.text()).toContain('Group 10');
    expect(chip.text()).not.toContain('Showcase ·');
  });
});

describe('TournamentFilters — one group, two stages (SB-1875 review)', () => {
  const TWICE = [
    {
      key: 'Final · Group A',
      division: 'Final',
      label: 'Group A',
      stage: 'final_groups',
      round: 'group_stage',
      matches: 2,
    },
    {
      key: 'Final · Group A',
      division: 'Final',
      label: 'Final · Group A',
      stage: 'final',
      round: 'final',
      matches: 1,
    },
  ];

  it('lists each as its own choice and emits the one picked', async () => {
    const w = mountWith({ groups: TWICE });
    const values = groupSelect(w)
      .findAll('option')
      .map(o => o.attributes('value'));
    expect(values).toEqual([
      '',
      'final_groups|Final · Group A',
      'final|Final · Group A',
    ]);
    // The text says which stage each one is.
    expect(
      groupSelect(w)
        .findAll('option')
        .map(o => o.text())
    ).toEqual([
      'All groups',
      'Final · Group A — final_groups (2)',
      'Final · Group A — final (1)',
    ]);
    await groupSelect(w).setValue('final|Final · Group A');
    expect(w.emitted('update:group')).toEqual([['Final · Group A', TWICE[1]]]);
  });

  it('reflects the option of the picked stage', () => {
    const w = mountWith({
      groups: TWICE,
      selectedGroup: 'Final · Group A',
      selectedGroupStage: 'final',
    });
    expect(groupSelect(w).element.value).toBe('final|Final · Group A');
  });
});
