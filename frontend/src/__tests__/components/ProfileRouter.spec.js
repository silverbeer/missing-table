import { beforeEach, describe, expect, it } from 'vitest';
import { shallowMount } from '@vue/test-utils';
import ProfileRouter from '@/components/ProfileRouter.vue';
import { useAuthStore } from '@/stores/auth';

const CLUB = { id: 1, primary_color: '#B38B00', secondary_color: '#1E3A8A' };

describe("My Profile wears the club's colours (SB-2231)", () => {
  const auth = useAuthStore();
  beforeEach(() => {
    auth.state.loading = false;
    auth.state.session = { access_token: 'x' };
  });
  const fill = profile => {
    auth.state.profile = profile;
    return shallowMount(ProfileRouter)
      .find('.profile-content')
      .attributes('style')
      .match(/--club-fill: (#\w+)/)[1];
  };

  it.each(['club-fan', 'club_manager', 'team-manager', 'team-player'])(
    '%s: the club on the account',
    role => expect(fill({ role, club: CLUB })).toBe('#1E3A8A')
  );

  it("a player's club comes from their team", () => {
    expect(fill({ role: 'team-player', team: { club: CLUB } })).toBe('#1E3A8A');
  });

  it("no club: MT's own colours", () => {
    expect(fill({ role: 'team-fan', club: null, team: null })).toBe('#15235E');
  });
});
