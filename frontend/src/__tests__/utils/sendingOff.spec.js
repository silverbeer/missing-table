/**
 * Sendings-off from a match's events (SB-2118), mirroring
 * backend/sending_off.py (SB-2116). The case behind it: 2026-12-11, IFA U15
 * HG, #32 got two yellows and stayed "on" in MT.
 */
import { describe, it, expect } from 'vitest';
import {
  cardCounts,
  eligibilityQuestion,
  flaggedInLineup,
  isSecondYellow,
  sentOffIds,
  withoutSentOff,
} from '@/utils/sendingOff';

const card = (type, playerId = 365, extra = {}) => ({
  event_type: type,
  player_id: playerId,
  is_deleted: false,
  ...extra,
});
const Y = 'yellow_card';
const R = 'red_card';

describe('sendingOff', () => {
  it('counts a player’s cards, skipping deleted ones', () => {
    const events = [card(Y), card(Y, 365, { is_deleted: true }), card(R, 1)];
    expect(cardCounts(events, 365)).toEqual({ yellows: 1, reds: 0 });
    expect(cardCounts(events, null)).toEqual({ yellows: 0, reds: 0 });
  });

  it('a red, or two yellows, sends a player off', () => {
    expect([...sentOffIds([card(R)])]).toEqual([365]);
    expect([...sentOffIds([card(Y), card(Y)])]).toEqual([365]);
    expect(sentOffIds([card(Y)]).size).toBe(0);
    expect(sentOffIds([card(Y, null), card(Y, null)]).size).toBe(0);
    expect(sentOffIds(null).size).toBe(0);
  });

  it('knows when a yellow would be the second', () => {
    expect(isSecondYellow([card(Y)], 365)).toBe(true);
    expect(isSecondYellow([], 365)).toBe(false);
    expect(isSecondYellow([card(Y)], 366)).toBe(false);
  });

  it('drops sent-off players from a roster', () => {
    const roster = [{ id: 365 }, { id: 363 }];
    expect(withoutSentOff(roster, [card(R)])).toEqual([{ id: 363 }]);
    expect(withoutSentOff(roster, [])).toEqual(roster);
  });

  it('flags only the players picked in the lineup', () => {
    const risk = {
      players: [
        { player_id: 365, jersey_number: 32 },
        { player_id: 999, jersey_number: 1 },
      ],
    };
    expect(flaggedInLineup(risk, [{ position: 'ST', player_id: 365 }])).toEqual(
      [{ player_id: 365, jersey_number: 32 }]
    );
    expect(flaggedInLineup(null, [{ player_id: 365 }])).toEqual([]);
  });

  it('asks a question that leaves the decision to the scorer', () => {
    const q = eligibilityQuestion(
      { jersey_number: 32, player_name: 'Declan M' },
      { opponent: 'ALBION SC Los Angeles', match_date: '2026-12-11' }
    );
    expect(q.message).toContain(
      '#32 Declan M was sent off last match (vs ALBION SC Los Angeles, 2026-12-11).'
    );
    expect(q.message).toContain('Rules differ by competition');
    expect(eligibilityQuestion({}, null).message).toMatch(
      /^This player was sent off last match\./
    );
  });
});
