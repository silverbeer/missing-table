import { describe, it, expect } from 'vitest';
import {
  goalHighlight,
  goalMinute,
  resultLabel,
  scorerLine,
} from '@/utils/igGoals';

// SB-2097: who scored, on the live Instagram cards.
describe('igGoals', () => {
  const match = { home_team_id: 1, away_team_id: 2 };
  const events = [
    {
      id: 5,
      event_type: 'goal',
      team_id: 2,
      match_minute: 90,
      extra_time: 3,
      player_name: ' Ann ',
      assist_player_name: '',
    },
    { id: 6, event_type: 'card', team_id: 1, match_minute: 10 },
  ];

  it('formats the minute, with stoppage time', () => {
    expect(goalMinute({ match_minute: 22 })).toBe("22'");
    expect(goalMinute(events[0])).toBe("90+3'");
    expect(goalMinute({})).toBe('');
  });

  it('finds the goal, its side, scorer and assist', () => {
    expect(goalHighlight(events, 5, match)).toEqual({
      side: 'away',
      minute: "90+3'",
      scorer: 'Ann',
      assist: null,
    });
  });

  it('no goal for an unknown or non-goal event', () => {
    expect(goalHighlight(events, 99, match)).toBeNull();
    expect(goalHighlight(events, 6, match)).toBeNull();
    expect(goalHighlight(events, null, match)).toBeNull();
  });

  it('a scorer line skips names that were not recorded', () => {
    expect(
      scorerLine([
        { named: true, name: 'Smith', minute: "12'" },
        { named: false, name: 'Goal', minute: "31'" },
        { named: false, name: 'Goal', minute: '' },
      ])
    ).toBe("Smith 12', 31'");
    expect(scorerLine([])).toBe('');
  });

  it('labels a result', () => {
    expect(resultLabel({}, true)).toBe('Goal');
    expect(resultLabel({ match_status: 'completed' }, false)).toBe('Full time');
    expect(resultLabel({ halftime_start: 'x' }, false)).toBe('Half-time');
    expect(
      resultLabel({ halftime_start: 'x', second_half_start: 'y' }, false)
    ).toBe('Live');
  });
});
