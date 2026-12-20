import { describe, expect, it } from 'vitest';
import { needsLogin, visibleTabs } from '@/utils/mainTabs';

const ids = who =>
  visibleTabs({
    isAuthenticated: true,
    aiChat: false,
    hasLive: false,
    ...who,
  }).map(tab => tab.id);

describe('visibleTabs', () => {
  it('signed out: none, even with a match live', () => {
    expect(
      ids({ isAuthenticated: false, aiChat: true, hasLive: true })
    ).toEqual([]);
  });

  it('a fan gets the tabs everyone has, in order', () => {
    expect(ids({ role: 'somebody-new' })).toEqual([
      'table',
      'scores',
      'match-center',
      'ranking',
      'profile',
    ]);
  });

  it('an admin also gets Add Fixture, My Club and Admin', () => {
    expect(ids({ role: 'admin' })).toEqual(
      expect.arrayContaining(['add-match', 'my-club', 'admin'])
    );
  });

  it('takes either spelling of a role', () => {
    expect(ids({ role: 'team_manager' })).toEqual(
      ids({ role: 'team-manager' })
    );
  });

  it('calls Admin "Manage Club" for a club manager only', () => {
    const name = role =>
      visibleTabs({ isAuthenticated: true, role }).find(t => t.id === 'admin')
        .name;
    expect(name('club_manager')).toBe('Manage Club');
    expect(name('admin')).toBe('Admin');
  });

  it('Ask only when it is on; LIVE first when a match is on', () => {
    expect(ids({ role: 'admin' })).not.toContain('chat');
    expect(ids({ role: 'admin', aiChat: true })).toContain('chat');
    expect(ids({ role: 'admin', hasLive: true })[0]).toBe('live');
  });

  it('never lists a hidden tab', () => {
    expect(ids({ role: 'admin', aiChat: true })).not.toContain('qop');
  });
});

describe('needsLogin', () => {
  it('is true for a tab that needs one, false for one it does not know', () => {
    expect(needsLogin('table')).toBe(true);
    expect(needsLogin('live')).toBe(false);
  });
});
