/** What the Users editor sends (SB-803, SB-2252). */
import { describe, expect, it } from 'vitest';
import { lacksAffiliation, userChanges, userForm } from '@/utils/adminUsers';

const user = {
  role: 'team-player',
  team_id: 19,
  club_id: 1,
  assigned_age_group_id: 3,
  email: 'gabe@missingtable.local',
};

describe('userChanges', () => {
  it('is null when nothing changed, for a sign-in address too', () => {
    expect(userChanges(user, userForm(user))).toBeNull();
  });

  it('leaves out an email and an age group nobody touched', () => {
    const body = userChanges(user, { ...userForm(user), role: 'team-fan' });
    expect(body).toEqual({
      role: 'team-fan',
      team_id: 19,
      club_id: 1,
      android_user: false,
    });
  });

  it('sends an emptied email, which clears it', () => {
    const reachable = { ...user, email: 'a@b.com' };
    expect(
      userChanges(reachable, { ...userForm(reachable), email: ' ' }).email
    ).toBe('');
  });
});

describe('lacksAffiliation', () => {
  it.each([
    ['team_manager', 'team', true],
    ['team-fan', 'team', false],
    ['club-fan', 'club', true],
    ['admin', 'club', false],
    [null, 'team', false],
  ])('%s without a %s: %s', (role, kind, expected) => {
    expect(lacksAffiliation({ role }, kind)).toBe(expected);
  });
});
