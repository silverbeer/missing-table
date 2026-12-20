import { describe, expect, it } from 'vitest';
import {
  canAdvanceSlot,
  canForfeitSlot,
  canManageSlot,
  isForfeitTeam,
  isWinner,
  slotDate,
  slotTime,
  timeInputValue,
} from '@/utils/playoffSlot';

const slot = (over = {}) => ({
  round: 'quarterfinal',
  match_status: 'completed',
  home_team_id: 1,
  away_team_id: 2,
  home_club_id: 10,
  away_club_id: 20,
  home_score: 2,
  away_score: 1,
  ...over,
});
const admin = { isAdmin: true };
const teamManager = teamId => ({ isTeamManager: true, teamId });
const clubManager = clubId => ({ isClubManager: true, clubId });

describe('who won', () => {
  it('is the higher score of a finished match', () => {
    expect(isWinner(slot(), 'home')).toBe(true);
    expect(isWinner(slot(), 'away')).toBe(false);
    expect(isWinner(slot({ home_score: 0, away_score: 3 }), 'away')).toBe(true);
  });

  it('is nobody while it is live, level or has no score', () => {
    expect(isWinner(slot({ match_status: 'live' }), 'home')).toBe(false);
    expect(isWinner(slot({ away_score: 2 }), 'home')).toBe(false);
    expect(isWinner(slot({ away_score: null }), 'home')).toBe(false);
  });

  it('marks the side on 0 of a 3-0 forfeit, and only then', () => {
    const forfeit = slot({
      match_status: 'forfeit',
      home_score: 0,
      away_score: 3,
    });
    expect(isForfeitTeam(forfeit, 'home')).toBe(true);
    expect(isForfeitTeam(forfeit, 'away')).toBe(false);
    expect(
      isForfeitTeam({ ...forfeit, match_status: 'completed' }, 'home')
    ).toBe(false);
  });
});

describe('who can change a bracket match', () => {
  it('is an admin, or a manager of either side', () => {
    expect(canManageSlot(slot(), admin)).toBe(true);
    expect(canManageSlot(slot(), teamManager(2))).toBe(true);
    expect(canManageSlot(slot(), clubManager(10))).toBe(true);
  });

  it('is not anyone else', () => {
    expect(canManageSlot(slot(), null)).toBe(false);
    expect(canManageSlot(slot(), {})).toBe(false);
    expect(canManageSlot(slot(), teamManager(3))).toBe(false);
    expect(canManageSlot(slot(), clubManager(30))).toBe(false);
  });

  it('a manager without a club does not match a side without one', () => {
    expect(canManageSlot(slot({ home_club_id: null }), clubManager(null))).toBe(
      false
    );
  });
});

describe('sending the winner through', () => {
  it('is for an admin or the winner’s own manager', () => {
    expect(canAdvanceSlot(slot(), admin)).toBe(true);
    expect(canAdvanceSlot(slot(), teamManager(1))).toBe(true);
    expect(canAdvanceSlot(slot(), teamManager(2))).toBe(false);
    expect(canAdvanceSlot(slot(), clubManager(10))).toBe(true);
    expect(canAdvanceSlot(slot(), clubManager(20))).toBe(false);
  });

  it('needs a winner and a next round', () => {
    expect(canAdvanceSlot(slot({ round: 'final' }), admin)).toBe(false);
    expect(canAdvanceSlot(slot({ away_score: 2 }), admin)).toBe(false);
    expect(canAdvanceSlot(slot({ home_score: null }), admin)).toBe(false);
    expect(canAdvanceSlot(slot({ match_status: 'live' }), admin)).toBe(false);
  });
});

describe('declaring a forfeit', () => {
  it('needs both teams and a match that is not over', () => {
    expect(canForfeitSlot(slot({ match_status: 'scheduled' }), admin)).toBe(
      true
    );
    expect(canForfeitSlot(slot(), admin)).toBe(false);
    expect(
      canForfeitSlot(
        slot({ match_status: 'scheduled', away_team_id: null }),
        admin
      )
    ).toBe(false);
    expect(canForfeitSlot(slot({ match_status: 'scheduled' }), null)).toBe(
      false
    );
  });
});

describe('dates', () => {
  it('names the stored day and the local kick-off', () => {
    const local = new Date(2026, 5, 13, 9, 5).toISOString();
    expect(slotDate('2026-06-13')).toBe('Jun 13');
    expect(slotTime(local)).toMatch(/^9:05\sAM$/);
    expect(timeInputValue(local)).toBe('09:05');
  });

  it('is blank when nothing is set', () => {
    for (const f of [slotDate, slotTime, timeInputValue]) {
      expect(f(null)).toBe('');
    }
    expect(slotTime('nonsense')).toBe('');
  });
});
