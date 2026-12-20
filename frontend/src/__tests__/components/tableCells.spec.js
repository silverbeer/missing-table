import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import QopScore from '@/components/table/QopScore.vue';
import RankChange from '@/components/table/RankChange.vue';

const rank = change => mount(RankChange, { props: { change } }).text();
const qop = (score, change) =>
  mount(QopScore, { props: { score, change, label: 'ATT' } });

describe('RankChange', () => {
  it('shows the way and how far', () => {
    expect(rank(3)).toBe('▲ 3');
    expect(rank(-2)).toBe('▼ 2');
  });

  it('is a dash for no change and for no earlier week, never 0', () => {
    expect(rank(0)).toBe('—');
    expect(rank(null)).toBe('—');
  });
});

describe('QopScore', () => {
  it('shows the score with a signed change', () => {
    expect(qop(81.25, 1.5).text()).toMatch(/^81\.3\s*\+1\.5$/);
    const down = qop(80, -2);
    expect(down.text()).toMatch(/^80\.0\s*-2\.0$/);
    expect(down.get('span').attributes('title')).toBe(
      'ATT down 2 from prior week'
    );
  });

  it('is a dash when there is no score, and has no change to show', () => {
    const w = qop(null, null);
    expect(w.text()).toBe('—');
    expect(w.find('span').exists()).toBe(false);
  });
});
