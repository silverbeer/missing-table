/**
 * TournamentDayStrip.vue — one chip per tournament day (SB-1865).
 */

import { describe, it, expect, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import TournamentDayStrip from '@/components/TournamentDayStrip.vue';

const DAYS = [
  { date: '2026-12-02', count: 172 },
  { date: '2026-12-03', count: 156 },
  { date: '2026-12-04', count: null },
];

const mountStrip = props =>
  mount(TournamentDayStrip, {
    props: { days: DAYS, selected: '2026-12-03', ...props },
  });
const chips = w => w.findAll('[data-testid="day-chip"]');

describe('TournamentDayStrip', () => {
  it('renders a chip per day with weekday, date and count', () => {
    const w = mountStrip();
    expect(chips(w)).toHaveLength(3);
    expect(chips(w)[0].text()).toContain('Wed');
    expect(chips(w)[0].text()).toContain('2');
    expect(chips(w)[0].text()).toContain('172');
  });

  it('shows no number for a day that was not counted', () => {
    const w = mountStrip();
    expect(chips(w)[2].text()).toBe('Fri4');
    expect(chips(w)[2].attributes('aria-label')).not.toContain('0 matches');
  });

  it('marks the selected day with aria-pressed and aria-current', () => {
    const w = mountStrip();
    const [a, b] = chips(w);
    expect(b.attributes('aria-pressed')).toBe('true');
    expect(b.attributes('aria-current')).toBe('date');
    expect(a.attributes('aria-pressed')).toBe('false');
    expect(a.attributes('aria-current')).toBeUndefined();
  });

  it('marks today', () => {
    const w = mountStrip({ today: '2026-12-02' });
    expect(chips(w)[0].attributes('data-today')).toBe('true');
    expect(chips(w)[0].text()).toContain('Today');
    expect(chips(w)[0].attributes('aria-label')).toMatch(/^Today, /);
    expect(chips(w)[1].attributes('data-today')).toBe('false');
  });

  it('emits the day tapped', async () => {
    const w = mountStrip();
    await chips(w)[2].trigger('click');
    expect(w.emitted('update:day')).toEqual([['2026-12-04']]);
  });

  it('steps with the arrows', async () => {
    const w = mountStrip();
    await w.find('[data-testid="day-prev"]').trigger('click');
    await w.find('[data-testid="day-next"]').trigger('click');
    expect(w.emitted('update:day')).toEqual([['2026-12-02'], ['2026-12-04']]);
  });

  it('disables the arrows at either end', async () => {
    const first = mountStrip({ selected: '2026-12-02' });
    expect(
      first.find('[data-testid="day-prev"]').attributes('disabled')
    ).toBeDefined();
    expect(
      first.find('[data-testid="day-next"]').attributes('disabled')
    ).toBeUndefined();
    await first.find('[data-testid="day-prev"]').trigger('click');
    expect(first.emitted('update:day')).toBeUndefined();

    const last = mountStrip({ selected: '2026-12-04' });
    expect(
      last.find('[data-testid="day-next"]').attributes('disabled')
    ).toBeDefined();
  });

  it('labels the arrows for screen readers', () => {
    const w = mountStrip();
    expect(w.find('[data-testid="day-prev"]').attributes('aria-label')).toBe(
      'Previous day'
    );
    expect(w.find('[data-testid="day-next"]').attributes('aria-label')).toBe(
      'Next day'
    );
  });
});

describe('TournamentDayStrip — centring the open day', () => {
  it('centres it within the strip’s own box', async () => {
    const w = mountStrip({ selected: '2026-12-02' });
    const scroller = w.find('.day-scroller');
    // The scroller is the chips' offsetParent, so offsetLeft is measured
    // from the strip and not from the sticky bar around it.
    expect(scroller.classes()).toContain('relative');
    const box = scroller.element;
    box.scrollTo = vi.fn();
    Object.defineProperty(box, 'clientWidth', { value: 200 });
    const chip = chips(w)[2].element;
    Object.defineProperty(chip, 'offsetLeft', { value: 300 });
    Object.defineProperty(chip, 'clientWidth', { value: 56 });
    await w.setProps({ selected: '2026-12-04' });
    await new Promise(r => setTimeout(r, 0));
    expect(box.scrollTo).toHaveBeenCalledWith({
      left: 300 - 100 + 28,
      behavior: 'smooth',
    });
  });
});
