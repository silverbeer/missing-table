/**
 * IgShareModal render mode (SB-2006): the headless renderer names the card
 * and waits for `render-state` to say it is drawable.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import IgShareModal from '@/components/IgShareModal.vue';
import {
  createMockMatch,
  createMockAuthStore,
} from '../helpers/matchFactories';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));
vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));
vi.mock('@zumer/snapdom', () => ({ snapdom: vi.fn() }));

const festMatch = (over = {}) =>
  createMockMatch({
    id: 501,
    tournament_id: 9,
    tournament_name: '2026 MLS NEXT Fest',
    tournament_location: 'Mesa, Arizona',
    match_date: '2026-12-02',
    ...over,
  });

const states = wrapper => wrapper.emitted('render-state')?.map(e => e[0]) ?? [];
const last = wrapper => states(wrapper).at(-1);

describe('IgShareModal — render mode (SB-2006)', () => {
  beforeEach(() => {
    mockAuthStore = createMockAuthStore();
  });

  it('emits nothing outside render mode', async () => {
    mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(null));
    const w = mount(IgShareModal, {
      props: { open: true, match: festMatch() },
    });
    await flushPromises();
    expect(w.emitted('render-state')).toBeUndefined();
  });

  it("waits for the matchup and the day's picks, then is ready", async () => {
    // Hold every request until released.
    const pending = [];
    mockAuthStore.apiRequest = vi.fn(() => new Promise(r => pending.push(r)));
    const w = mount(IgShareModal, {
      props: { open: true, match: festMatch(), renderTemplate: 'fest-post' },
    });
    await flushPromises();
    expect(last(w)).toBe('loading');
    pending.forEach(r => r(null));
    await flushPromises();
    expect(last(w)).toBe('ready');
  });

  it('draws the named template, not the default', async () => {
    mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(null));
    const w = mount(IgShareModal, {
      props: { open: true, match: festMatch(), renderTemplate: 'fest-post' },
    });
    await flushPromises();
    const card = w.findComponent({ name: 'IgShareCard' });
    expect(card.props('template')).toBe('fest-post');
  });

  it('a late Match of the Day pick never swaps the named card', async () => {
    mockAuthStore.apiRequest = vi.fn(url =>
      Promise.resolve(
        url.includes('/motd') ? { picks: [{ match: { id: 501 } }] } : null
      )
    );
    const w = mount(IgShareModal, {
      props: { open: true, match: festMatch(), renderTemplate: 'fest' },
    });
    await flushPromises();
    expect(w.findComponent({ name: 'IgShareCard' }).props('template')).toBe(
      'fest'
    );
    expect(last(w)).toBe('ready');
  });

  it('refuses the Match of the Day card for a match that is not the pick', async () => {
    mockAuthStore.apiRequest = vi.fn(url =>
      Promise.resolve(url.includes('/motd') ? { picks: [] } : null)
    );
    const w = mount(IgShareModal, {
      props: { open: true, match: festMatch(), renderTemplate: 'fest-motd' },
    });
    await flushPromises();
    expect(last(w)).toBe('error:template-unavailable');
  });

  it('refuses a Fest card for a match outside the Fest', async () => {
    mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(null));
    const w = mount(IgShareModal, {
      props: {
        open: true,
        match: createMockMatch({ tournament_name: null }),
        renderTemplate: 'fest',
      },
    });
    await flushPromises();
    expect(last(w)).toBe('error:template-unavailable');
  });

  it('names an unknown template', async () => {
    mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(null));
    const w = mount(IgShareModal, {
      props: { open: true, match: festMatch(), renderTemplate: 'nope' },
    });
    await flushPromises();
    expect(last(w)).toBe('error:unknown-template');
  });

  it('uses the given mode and side for a team card', async () => {
    mockAuthStore.apiRequest = vi.fn(() => Promise.resolve({ matches: [] }));
    const match = festMatch({ home_team_id: 11, away_team_id: 22 });
    const w = mount(IgShareModal, {
      props: {
        open: true,
        match,
        renderTemplate: 'fest-schedule',
        renderSide: 'away',
        renderMode: 'preview',
      },
    });
    await flushPromises();
    const urls = mockAuthStore.apiRequest.mock.calls.map(c => c[0]);
    expect(urls.some(u => u.includes('team_id=22'))).toBe(true);
    // No matches for the team: the card cannot be drawn, and says so.
    expect(last(w)).toBe('error:team-card');
  });

  it('puts the capture card on screen and hides the modal panel', async () => {
    mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(null));
    const w = mount(IgShareModal, {
      props: { open: true, match: festMatch(), renderTemplate: 'fest' },
    });
    await flushPromises();
    expect(w.find('[data-testid="ig-share-modal"]').classes()).toContain(
      'ig-render'
    );
  });
});
