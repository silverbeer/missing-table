/**
 * Result cards name the PK takers (SB-2130). Achilles FC 2-2 IFA at Fest
 * (match 12853, 2026-12-12): IFA won 3-1 on pens, best of 3, IFA first:
 * #48 ✓, Achilles ✓, #46 ✓, Achilles ✕, #40 ✓.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import IgShareCard from '@/components/IgShareCard.vue';
import { createMockMatch } from '../helpers/matchFactories';
import { kickLine } from '@/utils/igGoals';

const ACHILLES = 10;
const IFA = 20;

const RESULT_TEMPLATES = [
  'fest',
  'fest-photo',
  'fest-post',
  'split',
  'stadium',
  'overlay',
  'motw',
  'tournament-round',
];

const match = overrides =>
  createMockMatch({
    home_team_id: ACHILLES,
    away_team_id: IFA,
    home_team_name: 'Achilles FC',
    away_team_name: 'IFA',
    age_group_name: 'U15',
    tournament_name: '2026 MLS NEXT Fest',
    match_status: 'completed',
    home_score: 2,
    away_score: 2,
    home_penalty_score: 1,
    away_penalty_score: 3,
    ...overrides,
  });

let id = 100;
const kick = (team_id, penalty_scored, player_name = null) => ({
  id: id++,
  event_type: 'penalty_kick',
  team_id,
  penalty_scored,
  player_name,
  created_at: `2026-12-12T16:0${id % 10}:00Z`,
});

const KICKS = [
  kick(IFA, true, 'Kicker 48'),
  kick(ACHILLES, true),
  kick(IFA, true, '#46'),
  kick(ACHILLES, false),
  kick(IFA, true, 'Kicker 40'),
];

const card = (template, props = {}) =>
  mount(IgShareCard, {
    props: {
      match: match(),
      mode: 'result',
      template,
      events: KICKS,
      ...props,
    },
  });

const pkText = w =>
  w
    .findAll('[data-testid^="ig-kick-"], [data-testid^="ig-fest-pk-"]')
    .map(n => n.text())
    .join(' | ');

describe('result cards name the PK takers (SB-2130)', () => {
  it.each(RESULT_TEMPLATES)('%s: lists every kicker in order', template => {
    const text = pkText(card(template));
    expect(text).toContain('Kicker 48');
    expect(text).toContain('#46');
    expect(text).toContain('Kicker 40');
    expect(text.indexOf('Kicker 48')).toBeLessThan(text.indexOf('#46'));
    expect(text.indexOf('#46')).toBeLessThan(text.indexOf('Kicker 40'));
    // Achilles' kickers were not recorded: shown as absent, never guessed.
    expect(text).toContain('—');
    expect(text).toContain('✕');
  });

  it.each(RESULT_TEMPLATES)(
    '%s: a PK score with no kicks recorded shows no takers',
    template => {
      expect(pkText(card(template, { events: [] }))).toBe('');
    }
  );

  it.each(RESULT_TEMPLATES)(
    '%s: kicks without a shootout result show nothing',
    template => {
      const w = card(template, {
        match: match({ home_penalty_score: null, away_penalty_score: null }),
      });
      expect(pkText(w)).toBe('');
    }
  );

  it('kicks are never listed as goals', () => {
    const w = card('stadium');
    expect(w.findAll('[data-testid="ig-scorer-home"]')).toHaveLength(0);
    expect(w.findAll('[data-testid="ig-scorer-away"]')).toHaveLength(0);
    expect(w.findAll('[data-testid="ig-kick-away"]')).toHaveLength(3);
    expect(w.findAll('[data-testid="ig-kick-home"]')).toHaveLength(2);
  });

  it('goals and kicks both show when the match had both', () => {
    const goal = {
      id: 1,
      event_type: 'goal',
      team_id: IFA,
      player_name: 'Scorer 9',
      match_minute: 30,
    };
    const w = card('stadium', { events: [goal, ...KICKS] });
    expect(w.findAll('[data-testid="ig-scorer-away"]')).toHaveLength(1);
    expect(w.findAll('[data-testid="ig-kick-away"]')).toHaveLength(3);
  });

  it('fest: a long sudden death is cut short, goals give up rows', () => {
    const goals = [1, 2, 3, 4].map(n => ({
      id: n,
      event_type: 'goal',
      team_id: IFA,
      player_name: `Scorer ${n}`,
      match_minute: n * 10,
    }));
    const long = Array.from({ length: 8 }, () => kick(IFA, true, 'K'));
    const w = card('fest', { events: [...goals, ...long] });
    expect(w.findAll('[data-testid="ig-fest-pk-away"]')).toHaveLength(5);
    const panel = w.find('[data-testid="ig-fest-scorers-away"]').text();
    expect(panel).toContain('+3 more');
    expect(panel).toContain('+2 more');
  });

  it('kickLine reads in order, absent kicker as a dash', () => {
    expect(
      kickLine([
        { name: '#48', scored: true },
        { name: null, scored: false },
      ])
    ).toBe('PK #48 ✓ · — ✕');
    expect(kickLine([])).toBe('');
  });
});
