/**
 * Fest Match of the Day card helpers (SB-1930).
 *
 * A pick's blurb and reasons are optional; absent stays absent (null / []),
 * never an empty line on the card.
 */

import { describe, it, expect } from 'vitest';
import {
  clampCopy,
  MOTD_BLURB_MAX,
  MOTD_REASON_MAX,
  motdBlurb,
  motdCopySizes,
  motdDayLabel,
  motdPickFor,
  motdReasons,
  motdSlotLabel,
  motdTeamLine,
} from '@/utils/festMotd';

const match = (over = {}) => ({
  id: 501,
  age_group_name: 'U17',
  tournament_group: 'Pro Player Pathway · Group 2',
  tournament_location: 'Mesa, Arizona',
  scheduled_kickoff: '2026-12-03T03:00:00Z',
  match_date: '2026-12-02',
  ...over,
});

const pick = (over = {}) => ({
  match_date: '2026-12-02',
  age_group: 'U17',
  age_group_id: 5,
  stage: 'ppp',
  stage_label: 'Pro Player Pathway',
  blurb: 'Two unbeaten sides.',
  reasons: [{ text: 'Top of their groups', kind: 'table' }],
  match: match(),
  ...over,
});

describe('motdPickFor', () => {
  it('finds the pick whose match is this one', () => {
    const picks = [pick({ match: match({ id: 7 }) }), pick()];
    expect(motdPickFor(picks, 501)).toBe(picks[1]);
  });

  it('is null for a match that is not a pick, or no picks', () => {
    expect(motdPickFor([pick()], 9)).toBe(null);
    expect(motdPickFor(undefined, 501)).toBe(null);
    expect(motdPickFor([pick()], null)).toBe(null);
  });
});

describe('motdSlotLabel', () => {
  it('reads age group · stage label', () => {
    expect(motdSlotLabel(pick())).toBe('U17 · Pro Player Pathway');
  });

  it("falls back to the group's division when the pick has no label", () => {
    expect(motdSlotLabel(pick({ stage_label: null }))).toBe(
      'U17 · Pro Player Pathway'
    );
  });

  it('drops an unknown age group and an absent stage', () => {
    expect(
      motdSlotLabel(
        pick({
          age_group: null,
          stage_label: null,
          match: match({ age_group_name: 'Unknown', tournament_group: null }),
        })
      )
    ).toBe('');
  });
});

describe('motdDayLabel', () => {
  it('is the day in venue time, not the viewer’s', () => {
    // 03:00Z on Dec 3 is 8pm Dec 2 in Mesa.
    expect(motdDayLabel(pick())).toBe('WED DEC 2');
  });

  it("uses the pick's date when the match has no kickoff", () => {
    expect(
      motdDayLabel(
        pick({ match: match({ scheduled_kickoff: null, match_date: null }) })
      )
    ).toBe('WED DEC 2');
  });
});

describe('motdBlurb and motdReasons', () => {
  it('are null and [] for a pick with neither', () => {
    expect(motdBlurb(pick({ blurb: null }))).toBe(null);
    expect(motdBlurb(pick({ blurb: '   ' }))).toBe(null);
    expect(motdReasons(pick({ reasons: null }))).toEqual([]);
    expect(motdReasons(pick({ reasons: [] }))).toEqual([]);
    expect(motdBlurb(null)).toBe(null);
    expect(motdReasons(null)).toEqual([]);
  });

  it('keeps at most three reasons and skips empty ones', () => {
    const reasons = ['a', '', 'b', 'c', 'd'].map(text => ({ text }));
    expect(motdReasons(pick({ reasons }))).toEqual(['a', 'b', 'c']);
  });

  it('cuts long copy at a word, with an ellipsis', () => {
    const long = 'word '.repeat(80);
    const blurb = motdBlurb(pick({ blurb: long }));
    expect(blurb.length).toBeLessThanOrEqual(MOTD_BLURB_MAX);
    expect(blurb.endsWith('word…')).toBe(true);
    const [reason] = motdReasons(pick({ reasons: [{ text: long }] }));
    expect(reason.length).toBeLessThanOrEqual(MOTD_REASON_MAX);
  });

  it('leaves short copy alone', () => {
    expect(clampCopy('  Two  sides ', 50)).toBe('Two sides');
  });
});

describe('motdTeamLine', () => {
  it('reads conference · place of size', () => {
    expect(
      motdTeamLine({ conference: 'Northeast', position: 3, tableSize: 20 })
    ).toBe('Northeast · 3rd of 20');
  });

  it('is the conference alone without a table place, null without either', () => {
    expect(motdTeamLine({ conference: 'Frontier', position: null })).toBe(
      'Frontier'
    );
    expect(motdTeamLine({ conference: null, position: 1 })).toBe(null);
    expect(motdTeamLine(null)).toBe(null);
  });
});

describe('motdCopySizes', () => {
  it('sets less copy larger', () => {
    const short = motdCopySizes('Short.', []);
    const long = motdCopySizes('x'.repeat(180), ['y'.repeat(90)]);
    expect(short.blurb).toBeGreaterThan(long.blurb);
    expect(short.reason).toBeGreaterThan(long.reason);
  });
});
