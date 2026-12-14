/**
 * A second yellow and its red are one sending-off (SB-2135). Match 12669:
 * Declan M yellow 30+1, yellow 30+1, red 30+2 (added by hand) showed as
 * three cards, the red first.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { cardRows, byCardTime } from '@/utils/cardRows';
import CardIcon from '@/components/match/CardIcon.vue';

const IFA = 20;
const card = (id, type, extra = {}) => ({
  id,
  event_type: type,
  team_id: IFA,
  player_id: 9,
  player_name: 'Declan M',
  match_minute: 30,
  extra_time: 1,
  created_at: `2026-12-12T01:0${id}:00Z`,
  ...extra,
});

const kinds = rows => rows.map(r => `${r.player_name}:${r.kind}`);

describe('cardRows (SB-2135)', () => {
  it('two yellows and the red they bring are a yellow and a second yellow', () => {
    // Newest first, as events arrive.
    const events = [
      card(3, 'red_card', { extra_time: 2 }),
      card(2, 'yellow_card'),
      card(1, 'yellow_card'),
    ];
    const rows = cardRows(events, IFA);
    expect(kinds(rows)).toEqual(['Declan M:yellow', 'Declan M:second_yellow']);
    expect(rows.map(r => r.id)).toEqual([1, 2]);
  });

  it('the auto-recorded red at the same minute is folded in too', () => {
    const events = [
      card(1, 'yellow_card', { extra_time: null, match_minute: 20 }),
      card(2, 'yellow_card', { extra_time: null, match_minute: 61 }),
      card(3, 'red_card', { extra_time: null, match_minute: 61 }),
    ];
    expect(kinds(cardRows(events, IFA))).toEqual([
      'Declan M:yellow',
      'Declan M:second_yellow',
    ]);
  });

  it('a straight red stays a red', () => {
    expect(kinds(cardRows([card(1, 'red_card')], IFA))).toEqual([
      'Declan M:red',
    ]);
  });

  it('a yellow then a straight red keeps both', () => {
    const events = [
      card(1, 'yellow_card', { match_minute: 10, extra_time: null }),
      card(2, 'red_card', { match_minute: 50, extra_time: null }),
    ];
    expect(kinds(cardRows(events, IFA))).toEqual([
      'Declan M:yellow',
      'Declan M:red',
    ]);
  });

  it('yellows to different players are not merged', () => {
    const events = [
      card(1, 'yellow_card'),
      card(2, 'yellow_card', { player_id: 10, player_name: 'Other P' }),
    ];
    expect(kinds(cardRows(events, IFA))).toEqual([
      'Declan M:yellow',
      'Other P:yellow',
    ]);
  });

  it('unnamed cards are never treated as one player', () => {
    const anon = { player_id: null, player_name: null };
    const events = [card(1, 'yellow_card', anon), card(2, 'yellow_card', anon)];
    expect(cardRows(events, IFA).map(r => r.kind)).toEqual([
      'yellow',
      'yellow',
    ]);
  });

  it('matches by name when there is no roster id', () => {
    const named = { player_id: null };
    const events = [
      card(1, 'yellow_card', named),
      card(2, 'yellow_card', named),
    ];
    expect(cardRows(events, IFA).map(r => r.kind)).toEqual([
      'yellow',
      'second_yellow',
    ]);
  });

  it('only the given team, and not goals', () => {
    const events = [
      card(1, 'yellow_card', { team_id: 99 }),
      { id: 2, event_type: 'goal', team_id: IFA, match_minute: 5 },
    ];
    expect(cardRows(events, IFA)).toEqual([]);
  });

  it('sorts by minute, then stoppage time', () => {
    const a = { match_minute: 30, extra_time: 2, id: 1 };
    const b = { match_minute: 30, extra_time: 1, id: 2 };
    expect([a, b].sort(byCardTime)).toEqual([b, a]);
  });

  it('the second yellow icon is labelled as a sending-off', () => {
    const w = mount(CardIcon, { props: { kind: 'second_yellow' } });
    expect(w.attributes('aria-label')).toBe('Second yellow, sent off');
    expect(w.findAll('rect')).toHaveLength(2);
  });
});
