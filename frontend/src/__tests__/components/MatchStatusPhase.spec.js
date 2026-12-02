/**
 * SB-1958: a scheduled/tbd match's label from its kickoff and score.
 * The default fixture is a scraped match with no score.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { mount } from '@vue/test-utils';
import MatchStatusLabel from '@/components/ui/MatchStatusLabel.vue';
import {
  AWAITING_SCORE_AFTER_MS,
  unresolvedPhase,
} from '@/utils/tournamentStatus';

const KICKOFF = '2026-12-02T14:45:00Z'; // 7:45 AM in Arizona
const at = iso => new Date(iso);
const m = (over = {}) => ({
  match_status: 'tbd',
  match_date: '2026-12-02',
  scheduled_kickoff: KICKOFF,
  home_score: null,
  away_score: null,
  ...over,
});

describe('unresolvedPhase', () => {
  it.each([
    ['before kickoff', '2026-12-02T14:00:00Z', 'scheduled'],
    ['at kickoff', '2026-12-02T14:45:00Z', 'in_progress'],
    ['just under two hours on', '2026-12-02T16:44:59Z', 'in_progress'],
    ['two hours on', '2026-12-02T16:45:00Z', 'awaiting'],
    ['late the same day', '2026-12-02T23:00:00Z', 'awaiting'],
  ])('%s: %s', (_what, now, phase) => {
    expect(unresolvedPhase(m(), at(now))).toBe(phase);
  });

  it('the day after with no score is "not reported" (SB-889)', () => {
    expect(unresolvedPhase(m(), new Date(2026, 11, 3, 12))).toBe(
      'not_reported'
    );
  });

  it('a posted score is final whatever the stored status', () => {
    expect(
      unresolvedPhase(
        m({ home_score: 2, away_score: 1 }),
        at('2026-12-02T15:00:00Z')
      )
    ).toBe('final');
    expect(
      unresolvedPhase(
        m({ match_status: 'scheduled', home_score: 0, away_score: 0 }),
        at('2026-12-02T15:00:00Z')
      )
    ).toBe('final');
  });

  it('a half-entered score is not a result', () => {
    expect(
      unresolvedPhase(m({ home_score: 2 }), at('2026-12-02T15:00:00Z'))
    ).toBe('in_progress');
  });

  it('no kickoff time stays scheduled on the day', () => {
    expect(
      unresolvedPhase(
        m({ scheduled_kickoff: null }),
        at('2026-12-02T20:00:00Z')
      )
    ).toBe('scheduled');
  });

  it('other statuses keep their own label', () => {
    for (const s of [
      'live',
      'completed',
      'forfeit',
      'cancelled',
      'postponed',
    ]) {
      expect(
        unresolvedPhase(m({ match_status: s }), at('2026-12-02T20:00:00Z'))
      ).toBeNull();
    }
  });

  it('the threshold is two hours', () => {
    expect(AWAITING_SCORE_AFTER_MS).toBe(7_200_000);
  });
});

describe('MatchStatusLabel with kickoff and score', () => {
  afterEach(() => vi.useRealTimers());

  const label = (now, over = {}) => {
    vi.useFakeTimers();
    vi.setSystemTime(at(now));
    const match = m(over);
    return mount(MatchStatusLabel, {
      props: {
        status: match.match_status,
        matchDate: match.match_date,
        kickoff: match.scheduled_kickoff,
        homeScore: match.home_score,
        awayScore: match.away_score,
      },
    });
  };

  it.each([
    ['2026-12-02T14:00:00Z', {}, 'Scheduled'],
    ['2026-12-02T15:30:00Z', {}, 'In Progress'],
    ['2026-12-02T17:30:00Z', {}, 'Awaiting score'],
    ['2026-12-02T17:30:00Z', { home_score: 3, away_score: 1 }, 'Final'],
  ])('at %s reads the right label', (now, over, text) => {
    expect(label(now, over).text()).toBe(text);
  });

  it('never prints the raw TBD', () => {
    expect(label('2026-12-02T15:30:00Z').text()).not.toContain('TBD');
  });
});
