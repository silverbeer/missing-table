/**
 * TournamentFilters.vue — Age Group and Group controls for a large
 * tournament (SB-1749).
 *
 * The Group control has three states and only one of them renders: a list
 * shows it; an empty list (this age has no groups) and null (not known) both
 * hide it. A count is shown only when there is one — never "(0)" for unknown.
 */

import { describe, it, expect } from 'vitest';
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
    expect(w.emitted('update:group')).toEqual([['HD · A'], [null]]);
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
    expect(w.find('[role="dialog"]').exists()).toBe(true);
    await w.find('[data-testid="tournament-filters-done"]').trigger('click');
    expect(w.find('[role="dialog"]').exists()).toBe(false);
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
