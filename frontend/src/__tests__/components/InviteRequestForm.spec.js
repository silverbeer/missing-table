/**
 * InviteRequestForm.vue — who is asking (SB-2001).
 *
 * Team/Club and player-or-fan are required. A player names one team exactly
 * (age group, HG/AD, jersey number); a fan may follow a team or a whole club.
 * Public page: never the league's own words.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';

vi.mock('@/config/api', () => ({ getApiBaseUrl: () => 'http://test.example' }));
vi.mock('@/faro', () => ({ recordInviteRequest: vi.fn() }));

import InviteRequestForm from '@/components/InviteRequestForm.vue';
import {
  inviteRequestError,
  inviteRequestPayload,
  emptyInviteRequest,
} from '@/utils/inviteRequestForm';

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockResolvedValue({
    ok: true,
    json: () => Promise.resolve({ success: true, message: 'Thanks!' }),
  });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const fill = async (w, { role, team = 'IFA', age, level, number } = {}) => {
  await w.find('#invite-email').setValue('pat@example.com');
  await w.find('#invite-name').setValue('Pat');
  await w.find('[data-testid="invite-team"]').setValue(team);
  if (role) await w.find(`[data-role="${role}"]`).trigger('click');
  if (age) await w.find('[data-testid="invite-age-group"]').setValue(age);
  if (level) await w.find(`[data-level="${level}"]`).trigger('click');
  if (number != null) {
    await w.find('[data-testid="invite-jersey"]').setValue(String(number));
  }
};

const submit = async w => {
  await w.find('form').trigger('submit');
  await flushPromises();
};

const sentBody = () => JSON.parse(fetchMock.mock.calls[0][1].body);
const message = w => w.find('[data-testid="invite-request-message"]').text();

describe('InviteRequestForm', () => {
  it('sends a complete player request', async () => {
    const w = mount(InviteRequestForm);
    await fill(w, { role: 'player', age: 'U15', level: 'hg', number: 7 });
    await submit(w);
    expect(sentBody()).toMatchObject({
      team: 'IFA',
      requester_role: 'player',
      age_group: 'U15',
      team_level: 'hg',
      jersey_number: 7,
    });
    expect(message(w)).toBe('Thanks!');
  });

  it('sends a club fan with no age group or level', async () => {
    const w = mount(InviteRequestForm);
    await fill(w, { role: 'fan' });
    await submit(w);
    expect(sentBody()).toMatchObject({
      requester_role: 'fan',
      age_group: null,
      team_level: null,
      jersey_number: null,
    });
  });

  it('refuses a player with no jersey number, without sending', async () => {
    const w = mount(InviteRequestForm);
    await fill(w, { role: 'player', age: 'U15', level: 'ad' });
    await submit(w);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(message(w)).toBe('Players: enter a jersey number.');
  });

  it('refuses a request with no team or club', async () => {
    const w = mount(InviteRequestForm);
    await fill(w, { role: 'fan', team: '  ' });
    await submit(w);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(message(w)).toBe('Enter your team or club.');
  });

  it('asks player or fan before anything else about the team', async () => {
    const w = mount(InviteRequestForm);
    expect(w.find('[data-testid="invite-age-group"]').exists()).toBe(false);
    await fill(w);
    await submit(w);
    expect(message(w)).toBe('Choose player or fan.');
  });

  it('shows the jersey number to players only, and marks fan fields optional', async () => {
    const w = mount(InviteRequestForm);
    await w.find('[data-role="fan"]').trigger('click');
    expect(w.find('[data-testid="invite-jersey"]').exists()).toBe(false);
    expect(w.find('[data-testid="invite-fan-hint"]').exists()).toBe(true);
    expect(w.text()).toContain('(optional)');
    await w.find('[data-role="player"]').trigger('click');
    expect(w.find('[data-testid="invite-jersey"]').exists()).toBe(true);
    expect(w.text()).not.toContain('(optional)');
  });

  it('a second tap clears a level', async () => {
    const w = mount(InviteRequestForm);
    await w.find('[data-role="fan"]').trigger('click');
    const hg = w.find('[data-level="hg"]');
    await hg.trigger('click');
    expect(hg.attributes('aria-pressed')).toBe('true');
    await hg.trigger('click');
    expect(hg.attributes('aria-pressed')).toBe('false');
  });

  it('never names the league on this public page', async () => {
    const w = mount(InviteRequestForm);
    await w.find('[data-role="player"]').trigger('click');
    const text = w.html().toLowerCase();
    for (const word of ['homegrown', 'academy', 'mls']) {
      expect(text).not.toContain(word);
    }
  });

  it("shows the server's reason when it refuses", async () => {
    fetchMock.mockResolvedValue({
      ok: false,
      json: () => Promise.resolve({ detail: 'Choose an age group.' }),
    });
    const w = mount(InviteRequestForm);
    await fill(w, { role: 'fan', age: 'U16' });
    await submit(w);
    expect(message(w)).toBe('Choose an age group.');
  });
});

describe('inviteRequestForm utils', () => {
  const player = over => ({
    ...emptyInviteRequest(),
    team: 'IFA',
    requester_role: 'player',
    age_group: 'U15',
    team_level: 'hg',
    jersey_number: '7',
    ...over,
  });

  it('accepts jersey number 0', () => {
    expect(inviteRequestError(player({ jersey_number: '0' }))).toBe(null);
  });

  it('refuses a number outside 0-99', () => {
    expect(inviteRequestError(player({ jersey_number: '100' }))).toBe(
      'Jersey number must be 0 to 99.'
    );
    expect(inviteRequestError(player({ jersey_number: '4.5' }))).toBe(
      'Jersey number must be 0 to 99.'
    );
  });

  it('drops a jersey number when the player turned into a fan', () => {
    const body = inviteRequestPayload(player({ requester_role: 'fan' }));
    expect(body.jersey_number).toBe(null);
  });
});
