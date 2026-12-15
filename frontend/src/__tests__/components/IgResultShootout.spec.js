/**
 * Result cards show the shootout (SB-2126). A Fest Showcase game level after
 * regulation goes to PKs: FC Greater Boston Bolts 2–2 Indy Eleven, 3–1 pens
 * (2026-12-12, match 12734) drew as a bare "2–2" on the Full Time card.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import IgShareCard from '@/components/IgShareCard.vue';
import { createMockMatch } from '../helpers/matchFactories';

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

const bolts = overrides =>
  createMockMatch({
    home_team_name: 'FC Greater Boston Bolts',
    away_team_name: 'Indy Eleven',
    age_group_name: 'U15',
    tournament_name: '2026 MLS NEXT Fest',
    tournament_group: 'Showcase · Group 21',
    match_status: 'completed',
    home_score: 2,
    away_score: 2,
    home_penalty_score: 3,
    away_penalty_score: 1,
    ...overrides,
  });

const pk = (template, match, mode = 'result') =>
  mount(IgShareCard, { props: { match, mode, template } }).find(
    '[data-testid="ig-pk"]'
  );

describe('result cards show the shootout (SB-2126)', () => {
  it.each(RESULT_TEMPLATES)('%s: "3–1 pens" under a level score', template => {
    const line = pk(template, bolts());
    expect(line.exists()).toBe(true);
    expect(line.text()).toBe('3–1 pens');
  });

  it.each(RESULT_TEMPLATES)('%s: no PK line without a shootout', template => {
    const noShootout = bolts({
      home_penalty_score: null,
      away_penalty_score: null,
    });
    expect(pk(template, noShootout).exists()).toBe(false);
  });

  it('no PK line when one side of the shootout is missing, or the score is not level', () => {
    expect(pk('fest', bolts({ away_penalty_score: null })).exists()).toBe(
      false
    );
    expect(pk('fest', bolts({ home_score: 3 })).exists()).toBe(false);
  });

  it('no PK line on a preview', () => {
    expect(pk('fest', bolts(), 'preview').exists()).toBe(false);
  });
});
