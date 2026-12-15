/**
 * IgBracket (SB-2088): the bracket share card. Results show as scores,
 * matches not played show none (never 0), undrawn ones say TBD.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import IgBracket from '@/components/ig/IgBracket.vue';
import { bracketCard } from '@/utils/bracketLayout';

const team = (id, name) => ({ id, name, club: null });
const m = (id, round, home, away, over = {}) => ({
  id,
  tournament_round: round,
  home_team: home,
  away_team: away,
  home_score: null,
  away_score: null,
  match_status: 'scheduled',
  match_date: '2026-12-08',
  ...over,
});

const MATCHES = [
  m(1, 'semifinal', team(1, 'IFA'), team(2, 'NEFC'), {
    home_score: 3,
    away_score: 1,
    match_status: 'completed',
  }),
  m(2, 'semifinal', team(3, 'TSF Academy'), team(4, 'Strikers FC')),
];
const META = {
  tournamentName: '2026 MLS NEXT Fest',
  ageGroup: 'U16',
  group: 'GA Cup Qualifier Bracket C',
};
const mountCard = (format = 'story', matches = MATCHES) =>
  mount(IgBracket, { props: { card: bracketCard(matches, META), format } });

const root = w => w.find('[data-testid="ig-share-card"]');

describe('IgBracket', () => {
  it('heads the card with the bracket', () => {
    const w = mountCard();
    expect(w.find('[data-testid="bk-eyebrow"]').text()).toBe(
      'GA Cup Qualifier'
    );
    expect(w.find('[data-testid="bk-title"]').text()).toBe('Bracket C');
    expect(w.text()).toContain('U16');
  });

  it('draws each round, the final still TBD', () => {
    const w = mountCard();
    expect(
      w.findAll('[data-testid="bk-round"]').map(r => r.attributes('data-round'))
    ).toEqual(['semifinal', 'final']);
    expect(w.findAll('[data-testid="bk-tbd"]')).toHaveLength(1);
    expect(w.text()).toContain('Semi-finals · Dec 8');
  });

  it('shows a result, and no score for a match not played', () => {
    const w = mountCard();
    const scores = w.findAll('[data-testid="bk-score"]').map(s => s.text());
    expect(scores).toEqual(['3', '1']);
  });

  it('names the champion on the Story', () => {
    const final = m(3, 'final', team(1, 'IFA'), team(3, 'TSF Academy'), {
      home_score: 2,
      away_score: 0,
      match_status: 'completed',
    });
    const story = mountCard('story', [...MATCHES, final]);
    expect(story.find('[data-testid="bk-champion"]').text()).toContain('IFA');
    expect(root(story).attributes('data-phase')).toBe('complete');
  });

  it('comes in both sizes', () => {
    expect(root(mountCard('post')).attributes('data-format')).toBe('post');
    expect(root(mountCard('story')).attributes('data-format')).toBe('story');
  });
});
