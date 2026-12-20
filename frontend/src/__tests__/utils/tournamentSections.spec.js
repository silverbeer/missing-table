import { describe, expect, it } from 'vitest';
import {
  byKickoffAsc,
  currentStageLabel,
  emptyListText,
  formatDayBand,
  tournamentListSections,
} from '@/utils/tournamentSections';

const m = (id, round, over = {}) => ({
  id,
  tournament_round: round,
  match_date: '2026-12-03',
  match_status: 'scheduled',
  ...over,
});

describe('tournamentListSections', () => {
  it('orders sections as they are played and leaves empty ones out', () => {
    const sections = tournamentListSections([
      m(1, null),
      m(2, 'final'),
      m(3, 'group_stage'),
      m(4, 'semifinal'),
    ]);
    expect(sections.map(s => s.key)).toEqual(['group', 'knockout', 'untagged']);
    expect(sections[1].matches.map(x => x.id)).toEqual([4, 2]);
  });

  it('groups a section into days, in order', () => {
    const [section] = tournamentListSections([
      m(1, 'group_stage', { match_date: '2026-12-04' }),
      m(2, 'group_stage'),
    ]);
    expect(section.days.map(d => d.date)).toEqual(['2026-12-03', '2026-12-04']);
  });

  it('has nothing to say about no matches', () => {
    expect(tournamentListSections([])).toEqual([]);
  });
});

describe('byKickoffAsc', () => {
  it('sorts by date, then kick-off, then id', () => {
    const rows = [
      m(3, null, { match_date: '2026-12-04' }),
      m(2, null, { scheduled_kickoff: '2026-12-03T15:00:00Z' }),
      m(1, null, { scheduled_kickoff: '2026-12-03T15:00:00Z' }),
    ];
    expect(rows.sort(byKickoffAsc).map(r => r.id)).toEqual([1, 2, 3]);
  });
});

describe('currentStageLabel', () => {
  it('follows the live matches when there are any', () => {
    const group = m(1, 'group_stage');
    const final = m(2, 'final');
    expect(currentStageLabel([group])).toBe('Group stage');
    expect(currentStageLabel([group, final])).toBeNull();
    expect(currentStageLabel([group, { ...final, match_status: 'live' }])).toBe(
      'Knockout rounds'
    );
    expect(currentStageLabel([])).toBeNull();
  });
});

describe('formatDayBand', () => {
  it('reads the date as the day it says, whatever the time zone', () => {
    expect(formatDayBand('2026-12-03')).toMatch(/Thu.*3|3.*Thu/);
    expect(formatDayBand(null)).toBe('Date TBD');
  });
});

describe('emptyListText', () => {
  it('names what narrowed the list', () => {
    expect(emptyListText({ team: 'IFA · U15' })).toBe(
      'No IFA · U15 matches in this tournament yet.'
    );
    expect(
      emptyListText({ ageName: 'U15', day: 'Thursday', narrowed: ['AD Cup'] })
    ).toBe('No U15 AD Cup matches on Thursday.');
    expect(emptyListText({ day: 'Thursday' })).toBe('No matches on Thursday.');
    expect(
      emptyListText({ ageName: 'U15', narrowed: [null, 'Showcase'] })
    ).toBe('No U15 Showcase matches.');
    expect(emptyListText({ ageName: 'U15' })).toBe(
      'No U15 matches entered yet.'
    );
    expect(emptyListText({})).toBe('No matches entered yet.');
  });
});
