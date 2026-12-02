/**
 * MatchStatusLabel — under way vs live-scored (SB-910).
 *
 * Marking a match live meant two things at once: the ball is rolling, and
 * someone is driving the clock with an event feed. Most matches are the first
 * without the second — a parent marks it in progress and types in the score a
 * partner texts from the touchline. A pulsing "Live" on those promises a feed
 * nobody is producing.
 */

import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import MatchStatusLabel from '@/components/ui/MatchStatusLabel.vue';

const label = props => mount(MatchStatusLabel, { props });

describe('a match under way', () => {
  it('reads Live and pulses when it is being live-scored', () => {
    const w = label({ status: 'live', scoringMode: 'live' });
    expect(w.text()).toBe('Live');
    expect(w.classes()).toContain('animate-pulse');
  });

  it('reads In Progress, without a pulse, when it is not', () => {
    const w = label({ status: 'live', scoringMode: 'manual' });
    expect(w.text()).toBe('In Progress');
    expect(w.classes()).not.toContain('animate-pulse');
  });

  it('defaults to In Progress when the mode is absent', () => {
    // An older payload, or a caller that does not pass the prop. Claiming a
    // live feed we cannot confirm is the worse failure.
    expect(label({ status: 'live' }).text()).toBe('In Progress');
  });

  it('treats in_progress as an alias for live', () => {
    expect(label({ status: 'in_progress', scoringMode: 'live' }).text()).toBe(
      'Live'
    );
  });
});

describe('every other status is unchanged', () => {
  it.each([
    ['completed', 'Final'],
    ['forfeit', 'Forfeit'],
    ['cancelled', 'Cancelled'],
    ['postponed', 'Postponed'],
    // SB-1958: the scraper's 'tbd' is not shown raw; with no kickoff time
    // it reads as a fixture still to come.
    ['tbd', 'Scheduled'],
  ])('%s reads %s', (status, text) => {
    expect(label({ status }).text()).toBe(text);
  });

  it('renders nothing for an unknown status rather than guessing', () => {
    expect(label({ status: 'banana' }).find('span').exists()).toBe(false);
  });

  it('ignores the scoring mode on a finished match', () => {
    // scoring_mode stays 'live' after the whistle — it is provenance, not
    // state. It must not turn "Final" into "Live".
    // SB-1801 adds a quiet "· Scored live" note after it; the status itself
    // is still Final and never pulses.
    const w = label({ status: 'completed', scoringMode: 'live' });
    expect(w.text().startsWith('Final')).toBe(true);
    expect(w.text()).not.toMatch(/^Live/);
    expect(w.classes()).not.toContain('animate-pulse');
  });
});

describe('a finished match (SB-1801)', () => {
  it('says it was scored live when it was', () => {
    const w = label({ status: 'completed', scoringMode: 'live' });
    expect(w.text()).toContain('Final');
    expect(w.find('[data-testid="scored-live"]').text()).toContain(
      'Scored live'
    );
  });

  it('stays plain Final when it was entered by hand or the mode is absent', () => {
    expect(label({ status: 'completed', scoringMode: 'manual' }).text()).toBe(
      'Final'
    );
    expect(label({ status: 'completed' }).text()).toBe('Final');
  });

  it('never names a person or a role', () => {
    const t = label({ status: 'completed', scoringMode: 'live' }).text();
    expect(t).not.toMatch(/manager|admin|by /i);
  });
});
