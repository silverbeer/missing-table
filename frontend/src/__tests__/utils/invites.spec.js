/** What an invitation sends, and what it is called (SB-2252). */
import { describe, expect, it } from 'vitest';
import {
  canRetryTestflight,
  emptyInviteForm,
  invitedTo,
  inviteMessage,
  inviteRequest,
  inviteTypesFor,
} from '@/utils/invites';

const form = overrides => ({ ...emptyInviteForm(), ...overrides });

describe('inviteRequest', () => {
  const clubFan = form({
    inviteType: 'club_fan',
    clubId: 10,
    email: 'p@x.com',
  });

  it('sends a club invite from an admin or a club manager to its own address', () => {
    expect(inviteRequest(clubFan, { role: 'admin' })).toEqual({
      path: '/admin/club-fan',
      body: { club_id: 10, email: 'p@x.com', note: null },
    });
    expect(inviteRequest(clubFan, { role: 'club_manager' }).path).toBe(
      '/club-manager/club-fan'
    );
  });

  it('sends a number and a season with a player invite only', () => {
    const team = { teamId: 19, ageGroupId: '3', jerseyNumber: 7, seasonId: 4 };
    expect(
      inviteRequest(form({ inviteType: 'team_player', ...team }), {
        role: 'admin',
      })
    ).toEqual({
      path: '/admin/team-player',
      body: {
        invite_type: 'team_player',
        team_id: 19,
        age_group_id: 3,
        jersey_number: 7,
        season_id: 4,
        email: null,
        note: null,
      },
    });
    const manager = inviteRequest(
      form({ inviteType: 'team_manager', ...team }),
      {
        role: 'admin',
      }
    );
    expect(manager.path).toBe('/admin/team-manager');
    expect(manager.body).not.toHaveProperty('jersey_number');
  });

  it('keeps the app flags and the request link to admins', () => {
    const apps = { ...clubFan, iosBeta: true, androidUser: true };
    expect(
      inviteRequest(apps, { role: 'admin', requestId: 'r1' }).body
    ).toMatchObject({
      ios_beta: true,
      testflight_email: 'p@x.com',
      android_user: true,
      invite_request_id: 'r1',
    });
    expect(
      Object.keys(
        inviteRequest(apps, { role: 'club_manager', requestId: 'r1' }).body
      ).sort()
    ).toEqual(['club_id', 'email', 'note']);
  });
});

describe('invitedTo', () => {
  it('names the club, or the team and its age group', () => {
    expect(invitedTo({ club_id: 1, clubs: { name: 'IFA' } })).toBe('IFA');
    expect(invitedTo({ club_id: 1 })).toBe('Club 1');
    expect(
      invitedTo({ teams: { name: 'IFA' }, age_groups: { name: 'U15' } })
    ).toBe('IFA - U15');
    expect(invitedTo({})).toBe('—');
  });
});

describe('inviteMessage', () => {
  const invite = {
    invite_type: 'team_player',
    invite_code: 'ABC',
    expires_at: '2026-12-30T12:00:00Z',
  };

  it('says the role, the team and where to register', () => {
    const text = inviteMessage(invite, {
      origin: 'https://mt.test',
      orgName: 'IFA (U15)',
    });
    expect(text).toContain('as a Team Player for IFA (U15)!');
    expect(text).toContain('https://mt.test/register?code=ABC');
    expect(text).toContain('December 30, 2026');
    expect(text).not.toContain('shirt number');
  });

  it('mentions a shirt number when there is one', () => {
    expect(
      inviteMessage({ ...invite, jersey_number: 7 }, { origin: '' })
    ).toContain('shirt number #7');
  });
});

describe('canRetryTestflight', () => {
  it.each([
    ['failed', true],
    ['pending', true],
    ['added', false],
    ['removed', false],
    [null, false],
  ])('%s: %s', (testflight_status, expected) => {
    expect(canRetryTestflight({ testflight_status })).toBe(expected);
  });
});

describe('inviteTypesFor (SB-2273)', () => {
  const values = role => inviteTypesFor(role).map(t => t.value);

  it('offers an admin every type, Team Fan included', () => {
    expect(values('admin')).toEqual([
      'club_manager',
      'club_fan',
      'team_manager',
      'team_player',
      'team_fan',
    ]);
    expect(inviteTypesFor('admin')[4].label).toBe('Team Fan');
  });

  it('offers a club manager only what the server lets them send', () => {
    expect(values('club_manager')).toEqual(['club_fan']);
  });

  it('offers nothing to a role that may not invite', () => {
    expect(values('team_manager')).toEqual([]);
    expect(values(undefined)).toEqual([]);
  });

  it('every type offered goes to an address that accepts it', () => {
    for (const role of ['admin', 'club_manager']) {
      for (const { value } of inviteTypesFor(role)) {
        const { path } = inviteRequest(
          {
            ...emptyInviteForm(),
            inviteType: value,
            clubId: 1,
            teamId: 2,
            ageGroupId: 3,
          },
          { role }
        );
        expect(path).toMatch(
          role === 'admin'
            ? /^\/admin\/[a-z]+-[a-z]+$/
            : /^\/club-manager\/club-fan$/
        );
      }
    }
  });
});
