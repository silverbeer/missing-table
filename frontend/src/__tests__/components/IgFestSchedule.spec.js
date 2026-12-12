import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import IgFestSchedule from '@/components/ig/IgFestSchedule.vue';

const row = (id, extra = {}) => ({
  id,
  day: 'TUE',
  date: 'DEC 8',
  time: '3:15PM',
  isHome: true,
  vs: 'VS',
  opponent: { name: 'Nashville SC', logoUrl: null, initials: 'NAS' },
  stage: null,
  field: 'Field 7',
  status: 'upcoming',
  result: null,
  isNext: false,
  ...extra,
});
const final = (id, letter, score, extra = {}) =>
  row(id, {
    status: 'final',
    result: { letter, score, pens: null, live: false, own: 0, opp: 0 },
    ...extra,
  });

const schedule = over => ({
  teamName: 'New England Revolution',
  teamLogoUrl: null,
  teamInitials: 'NER',
  ageGroup: 'U15',
  phase: 'preview',
  eyebrow: 'Fest schedule',
  rows: [row(1), row(2)],
  record: { w: 0, d: 0, l: 0, gf: 0, ga: 0 },
  density: 'roomy',
  group: null,
  finish: null,
  scorers: null,
  ...over,
});

const mountCard = (over = {}, format = 'post') =>
  mount(IgFestSchedule, { props: { schedule: schedule(over), format } });

describe('IgFestSchedule (SB-1917)', () => {
  it('preview: kickoff on each chip, the field below, no record', () => {
    const w = mountCard();
    const chips = w.findAll('[data-testid="fs-chip"]').map(c => c.text());
    expect(chips).toEqual(['3:15PM', '3:15PM']);
    expect(w.find('.sub').text()).toBe('Field 7');
    expect(w.find('[data-testid="fs-record"]').exists()).toBe(false);
  });

  it('progress: result chips, NEXT with its kickoff, the record so far', () => {
    const w = mountCard({
      phase: 'progress',
      eyebrow: 'Fest so far · 1 of 2',
      rows: [final(1, 'W', '2–1'), row(2, { isNext: true })],
      record: { w: 1, d: 0, l: 0, gf: 2, ga: 1 },
    });
    const chips = w.findAll('[data-testid="fs-chip"]').map(c => c.text());
    expect(chips).toEqual(['W 2–1', 'NEXT']);
    expect(w.findAll('.sub')[1].text()).toBe('3:15PM · Field 7');
    expect(w.find('[data-testid="fs-record"]').text()).toContain('1-0-0');
    // No group finish mid-Fest, even if one were passed.
    expect(w.find('[data-testid="fs-finish"]').exists()).toBe(false);
  });

  it('recap: group finish and top scorers', () => {
    const w = mountCard({
      phase: 'recap',
      rows: [final(1, 'W', '2–1'), final(2, 'L', '0–1')],
      record: { w: 1, d: 0, l: 1, gf: 2, ga: 2 },
      group: 'Showcase · Group 4',
      finish: { position: 2, size: 4 },
      scorers: [{ name: 'Avery Cole', goals: 2 }],
    });
    expect(w.find('[data-testid="fs-finish"]').text()).toContain('2nd');
    expect(w.find('[data-testid="fs-finish"]').text()).toContain(
      'IN SHOWCASE G4'
    );
    expect(w.find('[data-testid="fs-scorers"]').text()).toContain(
      'Avery Cole 2'
    );
  });

  it('recap without logged goals or a finished group leaves both out', () => {
    const w = mountCard({
      phase: 'recap',
      rows: [final(1, 'W', '2–1')],
      record: { w: 1, d: 0, l: 0, gf: 2, ga: 1 },
    });
    expect(w.find('[data-testid="fs-scorers"]').exists()).toBe(false);
    expect(w.find('[data-testid="fs-finish"]').exists()).toBe(false);
  });

  it('knockout rows carry their stage; shootouts their penalties', () => {
    const w = mountCard({
      phase: 'recap',
      rows: [
        final(1, 'W', '1–1', {
          stage: 'Round of 16',
          result: {
            letter: 'W',
            score: '1–1',
            pens: '4–3 pens',
            live: false,
            own: 1,
            opp: 1,
          },
        }),
      ],
    });
    expect(w.find('.sub').text()).toBe('Round of 16 · 4–3 pens');
  });

  it('a result says no "Final": the chip shows it (SB-1968)', () => {
    const w = mountCard({ phase: 'recap', rows: [final(1, 'W', '5–0')] });
    expect(w.find('.sub').text()).not.toContain('Final');
  });

  it('a Club Day row leads with its team and league (SB-1968)', () => {
    const w = mountCard({
      phase: 'recap',
      rows: [
        final(1, 'W', '4–0', {
          stage: 'Showcase',
          label: 'IFA West · AD Showcase',
        }),
      ],
    });
    expect(w.find('.sub').text()).toBe('IFA West · AD Showcase');
  });

  it('story shows the big record; the post does not', () => {
    const over = {
      phase: 'recap',
      rows: [final(1, 'W', '2–1')],
      record: { w: 1, d: 0, l: 0, gf: 2, ga: 1 },
    };
    expect(
      mountCard(over, 'story').find('[data-testid="fs-big-record"]').text()
    ).toBe('1-0-0');
    expect(
      mountCard(over, 'post').find('[data-testid="fs-big-record"]').exists()
    ).toBe(false);
  });

  it('initials stand in for a missing crest', () => {
    const w = mountCard();
    expect(w.find('.crest-initials').text()).toBe('NER');
    expect(w.find('.opp-initials').text()).toBe('NAS');
  });
});

// SB-2122: MLS NEXT Fest scores a level Showcase match's shootout 2 / 1.
// Bayside FC 1–1 FC Delco, 5–4 on penalties, was drawn as "D 1-1" with a
// 1-1-0 record; it is a win, the PKs under the score, and a 2-0 W · L record.
describe('IgFestSchedule — shootouts worth points (SB-2122)', () => {
  const pkWin = (id, score, pens) =>
    final(id, 'W', score, {
      shootoutPoints: true,
      result: {
        letter: 'W',
        score,
        pens,
        shootoutPoints: true,
        live: false,
        own: 1,
        opp: 1,
      },
    });

  it('a PK win: "W 1–1" with "5–4 PK" under it, and a W · L record', () => {
    const w = mountCard({
      phase: 'recap',
      rows: [
        pkWin(12540, '1–1', '5–4 PK'),
        final(2, 'W', '2–0', { shootoutPoints: true }),
      ],
      record: { w: 2, d: 0, l: 0, gf: 3, ga: 1 },
    });
    const chip = w.find('[data-testid="fs-chip"]');
    expect(chip.classes()).toContain('chip--W');
    expect(chip.text()).toContain('W 1–1');
    expect(w.find('[data-testid="fs-chip-pk"]').text()).toBe('5–4 PK');
    // Said once: on the chip, not again on the sub line.
    expect(w.find('.sub').text()).not.toContain('PK');
    expect(w.find('[data-testid="fs-record"]').text()).toContain('2-0');
    expect(w.find('[data-testid="fs-record-label"]').text()).toBe('W · L');
  });

  it('a draw keeps the D column, flagged or not', () => {
    const w = mountCard({
      phase: 'recap',
      rows: [
        pkWin(12540, '1–1', '5–4 PK'),
        final(2, 'D', '0–0', { shootoutPoints: true }),
      ],
      record: { w: 1, d: 1, l: 0, gf: 1, ga: 1 },
    });
    expect(w.find('[data-testid="fs-record"]').text()).toContain('1-1-0');
    expect(w.find('[data-testid="fs-record-label"]').text()).toBe('W · D · L');
  });

  it('unflagged rows are drawn as before: W · D · L, pens on the sub line', () => {
    const w = mountCard({
      phase: 'recap',
      rows: [final(1, 'W', '2–1')],
      record: { w: 1, d: 0, l: 0, gf: 2, ga: 1 },
    });
    expect(w.find('[data-testid="fs-record"]').text()).toContain('1-0-0');
    expect(w.find('[data-testid="fs-record-label"]').text()).toBe('W · D · L');
    expect(w.find('[data-testid="fs-chip-pk"]').exists()).toBe(false);
  });
});
