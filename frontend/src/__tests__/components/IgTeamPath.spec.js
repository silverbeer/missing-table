import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import IgTeamPath from '@/components/ig/IgTeamPath.vue';

const result = (letter, score, pens = null) => ({
  letter,
  score,
  pens,
  live: false,
  own: 0,
  opp: 0,
});
const opp = (name, initials) => ({ name, initials, logoUrl: null, vs: 'VS' });
const rung = (key, label, state, extra = {}) => ({
  key,
  label,
  state,
  opponent: null,
  ...extra,
});

const path = over => ({
  teamName: 'New England Revolution',
  teamLogoUrl: null,
  teamInitials: 'NER',
  ageGroup: 'U15',
  tournamentName: '2026 Generation adidas Cup',
  bracket: 'Premier Playoff',
  group: {
    name: 'Group C',
    record: '1-1-1',
    games: [
      {
        id: 1,
        vs: 'VS',
        opponent: opp('Austin FC', 'AUS'),
        result: result('D', '1–1'),
      },
      {
        id: 2,
        vs: 'VS',
        opponent: opp('Vancouver', 'VW'),
        result: result('W', '2–1'),
      },
      { id: 3, vs: '@', opponent: opp('Cedar Stars', 'CSA'), result: null },
    ],
  },
  rungs: [
    rung('round_of_16', 'R16', 'lost', {
      opponent: opp('LA Galaxy', 'LA'),
      result: result('L', '0–1'),
      day: 'TUE',
      date: 'MAR 31',
    }),
    rung('quarterfinal', 'QF', 'dead'),
    rung('semifinal', 'SF', 'dead'),
    rung('final', 'FINAL', 'dead'),
  ],
  outcome: 'out',
  banner: 'OUT IN THE ROUND OF 16',
  eyebrow: 'KNOCKED OUT',
  ...over,
});

const mountCard = (over = {}, format = 'post') =>
  mount(IgTeamPath, { props: { path: path(over), format } });

describe('IgTeamPath (SB-1918)', () => {
  it('shows the tournament, the bracket and the age group', () => {
    const w = mountCard();
    expect(w.text()).toContain('2026 Generation adidas Cup');
    expect(w.find('[data-testid="tp-bracket"]').text()).toBe('Premier Playoff');
    expect(w.find('.age').text()).toBe('U15');
  });

  it('draws the group block with each game, an unplayed one as TBD', () => {
    const w = mountCard();
    expect(w.find('[data-testid="tp-group"]').text()).toContain(
      'GROUP STAGE · 1-1-1'
    );
    const chips = w
      .findAll('[data-testid="tp-group-game"] .chip')
      .map(c => c.text());
    expect(chips).toEqual(['D 1–1', 'W 2–1', 'TBD']);
  });

  it('a knocked-out run: the loss, empty rounds after, the banner', () => {
    const w = mountCard();
    const rungs = w.findAll('[data-testid="tp-rung"]');
    expect(rungs.map(r => r.attributes('data-state'))).toEqual([
      'lost',
      'dead',
      'dead',
      'dead',
    ]);
    expect(rungs[0].find('[data-testid="tp-chip"]').text()).toBe('L 0–1');
    expect(rungs[1].find('[data-testid="tp-chip"]').exists()).toBe(false);
    expect(w.find('[data-testid="tp-banner"]').text()).toBe(
      'OUT IN THE ROUND OF 16'
    );
  });

  it('the next round shows NEXT with its kickoff and field', () => {
    const w = mountCard({
      outcome: 'alive',
      eyebrow: 'STILL ALIVE',
      banner: 'INTO THE QUARTERFINALS',
      rungs: [
        rung('round_of_16', 'R16', 'won', {
          opponent: opp('Nashville SC', 'NAS'),
          result: result('W', '2–0'),
          day: 'TUE',
          date: 'MAR 31',
        }),
        rung('quarterfinal', 'QF', 'next', {
          opponent: opp('Real Salt Lake', 'RSL'),
          day: 'THU',
          date: 'APR 2',
          time: '10:00AM',
          field: 'Field 4',
        }),
        rung('semifinal', 'SF', 'future'),
        rung('final', 'FINAL', 'future'),
      ],
    });
    const qf = w.findAll('[data-testid="tp-rung"]')[1];
    expect(qf.find('[data-testid="tp-chip"]').text()).toBe('NEXT');
    expect(qf.find('.rung-sub').text()).toBe('THU APR 2 · 10:00AM · Field 4');
  });

  it('a shootout win says so', () => {
    const w = mountCard({
      rungs: [
        rung('semifinal', 'SF', 'won', {
          opponent: opp('LA Galaxy', 'LA'),
          result: result('W', '1–1', '4–2 pens'),
          day: 'FRI',
          date: 'APR 3',
        }),
        rung('final', 'FINAL', 'future'),
      ],
    });
    expect(w.find('.rung-sub').text()).toBe('FRI APR 3 · won 4–2 on pens');
  });

  it('no ladder and no group block when there are none', () => {
    const w = mountCard({
      group: null,
      rungs: [],
      outcome: 'group',
      banner: 'GROUP STAGE',
    });
    expect(w.find('[data-testid="tp-ladder"]').exists()).toBe(false);
    expect(w.find('[data-testid="tp-group"]').exists()).toBe(false);
  });

  it('the champions Story leads with the trophy and drops the banner', () => {
    const over = {
      outcome: 'champion',
      eyebrow: 'CHAMPIONS',
      banner: 'CHAMPIONS',
    };
    const story = mountCard(over, 'story');
    expect(story.find('.champions-big').exists()).toBe(true);
    expect(story.find('[data-testid="tp-banner"]').exists()).toBe(false);
    const post = mountCard(over, 'post');
    expect(post.find('.champions-big').exists()).toBe(false);
    expect(post.find('[data-testid="tp-banner"]').text()).toBe('CHAMPIONS');
  });
});
