/**
 * IgShareModal.vue Tests (SB-32)
 *
 * Covers: open/close, file validation, mode selection, upload happy path,
 * graceful 503 (R2 not configured), and download trigger.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import IgShareModal from '@/components/IgShareModal.vue';
import {
  createMockMatch,
  createCompletedMatch,
  createMockAuthStore,
} from '../helpers/matchFactories';

let mockAuthStore;

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => mockAuthStore,
}));

vi.mock('@/config/api', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
}));

// html2canvas mock: returns a fake canvas whose toBlob yields a PNG blob.
vi.mock('html2canvas', () => ({
  default: vi.fn(() =>
    Promise.resolve({
      toBlob: cb => cb(new Blob(['fake-png'], { type: 'image/png' })),
    })
  ),
}));

// Stub URL.createObjectURL/revokeObjectURL — happy-dom doesn't implement them.
beforeEach(() => {
  globalThis.URL.createObjectURL = vi.fn(() => 'blob:fake/url');
  globalThis.URL.revokeObjectURL = vi.fn();
});

const makeFile = ({
  name = 'photo.jpg',
  type = 'image/jpeg',
  size = 1024,
} = {}) => {
  const blob = new Blob([new Uint8Array(size)], { type });
  return new File([blob], name, { type });
};

// Defaults to the manager case (canPersistPhoto: true) because most of
// these tests exercise the photo-upload path. SB-659 made persistence
// opt-in, so a viewer without edit rights skips the upload entirely —
// covered separately in the "photo persistence permission" block.
const mountModal = (props = {}) =>
  mount(IgShareModal, {
    props: {
      open: true,
      match: createMockMatch(),
      canPersistPhoto: true,
      ...props,
    },
    // The Story post button (SB-2106) asks its own question; tested on its own.
    global: { stubs: { InstagramStoryPost: true } },
  });

describe('IgShareModal', () => {
  describe('Post to Instagram Story (SB-2106)', () => {
    beforeEach(() => {
      mockAuthStore = createMockAuthStore();
    });

    it('sits under every card, with the card on screen and its drawing', async () => {
      const wrapper = mountModal();
      const ids = wrapper
        .findAll('[data-testid^="ig-template-"]')
        .map(o => o.attributes('data-testid').replace('ig-template-', ''))
        .filter(id => id !== 'picker');
      expect(ids.length).toBeGreaterThan(1);
      for (const id of ids) {
        await wrapper
          .find(`[data-testid="ig-template-${id}"]`)
          .trigger('click');
        const post = wrapper.findComponent({ name: 'InstagramStoryPost' });
        expect(post.exists()).toBe(true);
        expect(post.props('template')).toBe(id);
        expect(post.props('matchId')).toBe(wrapper.props('match').id);
        expect(typeof post.props('capture')).toBe('function');
      }
    });

    it('is not on the render page', () => {
      const wrapper = mountModal({ renderTemplate: 'stadium' });
      expect(
        wrapper.findComponent({ name: 'InstagramStoryPost' }).exists()
      ).toBe(false);
    });
  });

  beforeEach(() => {
    mockAuthStore = createMockAuthStore();
  });

  describe('open/close', () => {
    it('does not render when open=false', () => {
      const wrapper = mountModal({ open: false });
      expect(wrapper.find('[data-testid="ig-share-modal"]').exists()).toBe(
        false
      );
    });

    it('renders when open=true', () => {
      const wrapper = mountModal({ open: true });
      expect(wrapper.find('[data-testid="ig-share-modal"]').exists()).toBe(
        true
      );
    });

    it('emits close when the close button is clicked', async () => {
      const wrapper = mountModal();
      await wrapper.find('[data-testid="ig-close-button"]').trigger('click');
      expect(wrapper.emitted('close')).toBeTruthy();
    });

    it('emits close when clicking the backdrop', async () => {
      const wrapper = mountModal();
      await wrapper.find('[data-testid="ig-share-modal"]').trigger('click');
      expect(wrapper.emitted('close')).toBeTruthy();
    });
  });

  describe('template picker', () => {
    it('always shows overlay, split, and stadium options', () => {
      const wrapper = mountModal();
      expect(wrapper.find('[data-testid="ig-template-overlay"]').exists()).toBe(
        true
      );
      expect(wrapper.find('[data-testid="ig-template-split"]').exists()).toBe(
        true
      );
      expect(wrapper.find('[data-testid="ig-template-stadium"]').exists()).toBe(
        true
      );
    });

    it('hides Tournament Round when the match has no tournament_round', () => {
      const wrapper = mountModal();
      expect(
        wrapper.find('[data-testid="ig-template-tournament-round"]').exists()
      ).toBe(false);
    });

    it('shows Tournament Round and defaults to it when round is set', () => {
      const wrapper = mountModal({
        match: createMockMatch({
          tournament_name: '2026 MLS NEXT Cup',
          tournament_round: 'quarterfinal',
        }),
      });
      const opt = wrapper.find('[data-testid="ig-template-tournament-round"]');
      expect(opt.exists()).toBe(true);
      expect(opt.attributes('aria-checked')).toBe('true');
    });

    it('defaults to overlay when no tournament round', () => {
      const wrapper = mountModal();
      expect(
        wrapper
          .find('[data-testid="ig-template-overlay"]')
          .attributes('aria-checked')
      ).toBe('true');
    });

    it('switches template when user clicks an option', async () => {
      const wrapper = mountModal();
      await wrapper.find('[data-testid="ig-template-split"]').trigger('click');
      expect(
        wrapper
          .find('[data-testid="ig-template-split"]')
          .attributes('aria-checked')
      ).toBe('true');
    });
  });

  describe('mode toggle', () => {
    it('hides the mode toggle on scheduled matches', () => {
      const wrapper = mountModal({ match: createMockMatch() });
      expect(wrapper.find('[data-testid="ig-mode-preview"]').exists()).toBe(
        false
      );
    });

    it('shows the mode toggle on completed matches and defaults to result', () => {
      const wrapper = mountModal({ match: createCompletedMatch() });
      expect(wrapper.find('[data-testid="ig-mode-result"]').exists()).toBe(
        true
      );
      expect(
        wrapper
          .find('[data-testid="ig-mode-result"]')
          .attributes('aria-selected')
      ).toBe('true');
    });

    it('switches mode when user clicks preview', async () => {
      const wrapper = mountModal({ match: createCompletedMatch() });
      await wrapper.find('[data-testid="ig-mode-preview"]').trigger('click');
      expect(
        wrapper
          .find('[data-testid="ig-mode-preview"]')
          .attributes('aria-selected')
      ).toBe('true');
    });
  });

  describe('file validation', () => {
    it('rejects non-JPEG/PNG files', async () => {
      const wrapper = mountModal();
      const input = wrapper.find('[data-testid="ig-file-input"]');
      Object.defineProperty(input.element, 'files', {
        value: [makeFile({ type: 'image/gif', name: 'animated.gif' })],
        configurable: true,
      });
      await input.trigger('change');
      expect(wrapper.find('[data-testid="ig-file-error"]').text()).toMatch(
        /JPEG or PNG/i
      );
    });

    it('rejects files over 5MB', async () => {
      const wrapper = mountModal();
      const oversized = makeFile({
        type: 'image/jpeg',
        size: 6 * 1024 * 1024,
      });
      const input = wrapper.find('[data-testid="ig-file-input"]');
      Object.defineProperty(input.element, 'files', {
        value: [oversized],
        configurable: true,
      });
      await input.trigger('change');
      expect(wrapper.find('[data-testid="ig-file-error"]').text()).toMatch(
        /too large/i
      );
    });

    it('accepts a valid JPEG and shows file metadata', async () => {
      const wrapper = mountModal();
      const input = wrapper.find('[data-testid="ig-file-input"]');
      Object.defineProperty(input.element, 'files', {
        value: [makeFile()],
        configurable: true,
      });
      await input.trigger('change');
      expect(wrapper.find('[data-testid="ig-file-error"]').exists()).toBe(
        false
      );
      expect(wrapper.find('[data-testid="ig-file-meta"]').text()).toContain(
        'photo.jpg'
      );
    });
  });

  describe('download flow', () => {
    const attachFile = async wrapper => {
      const input = wrapper.find('[data-testid="ig-file-input"]');
      Object.defineProperty(input.element, 'files', {
        value: [makeFile()],
        configurable: true,
      });
      await input.trigger('change');
    };

    it('uploads the photo and triggers a download on click', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.resolve({
          photo_url: 'https://r2/signed',
          photo_key: 'matches/1/abc.jpg',
          expires_in: 3600,
          bytes: 1024,
        })
      );
      const wrapper = mountModal();
      await attachFile(wrapper);

      await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
      await flushPromises();

      expect(mockAuthStore.apiRequest).toHaveBeenCalledTimes(1);
      const [url, options] = mockAuthStore.apiRequest.mock.calls[0];
      expect(url).toContain('/api/matches/1/photo');
      expect(options.method).toBe('POST');
      expect(options.body).toBeInstanceOf(FormData);
      expect(wrapper.emitted('photo-uploaded')).toBeTruthy();
    });

    it('still generates a card when R2 returns 503 (not configured)', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(
          new Error('Cloudflare R2 is not configured. Set R2_ACCOUNT_ID...')
        )
      );
      const wrapper = mountModal();
      await attachFile(wrapper);

      await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
      await flushPromises();

      expect(wrapper.find('[data-testid="ig-upload-error"]').text()).toMatch(
        /not configured/i
      );
      // photo-uploaded should NOT be emitted on failure.
      expect(wrapper.emitted('photo-uploaded')).toBeFalsy();
    });

    it('surfaces a generic error for unknown upload failures', async () => {
      mockAuthStore.apiRequest = vi.fn(() =>
        Promise.reject(new Error('something exploded'))
      );
      const wrapper = mountModal();
      await attachFile(wrapper);

      await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
      await flushPromises();

      expect(wrapper.find('[data-testid="ig-upload-error"]').text()).toMatch(
        /failed/i
      );
    });
  });
});

describe('IgShareModal — photo persistence permission (SB-659)', () => {
  beforeEach(() => {
    mockAuthStore = createMockAuthStore();
  });

  it('does not upload the photo when the viewer cannot persist', async () => {
    // A player generating a card for their own match: the photo stays in
    // their browser and no write is attempted. Previously the whole modal
    // was hidden from them; now it works, minus persistence.
    const wrapper = mountModal({ canPersistPhoto: false });

    const input = wrapper.find('[data-testid="ig-file-input"]');
    Object.defineProperty(input.element, 'files', {
      value: [makeFile()],
      configurable: true,
    });
    await input.trigger('change');
    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();

    expect(mockAuthStore.apiRequest).not.toHaveBeenCalled();
  });

  it('still lets that viewer generate a card', async () => {
    const wrapper = mountModal({ canPersistPhoto: false });
    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();

    // No upload error surfaced — skipping persistence is normal here, not
    // a failure the user should be told about.
    expect(wrapper.find('[data-testid="ig-upload-error"]').exists()).toBe(
      false
    );
  });
});

describe('IgShareModal — accent picker (SB-659)', () => {
  beforeEach(() => {
    mockAuthStore = createMockAuthStore();
  });

  it('offers both clubs plus the Missing Table default', () => {
    const wrapper = mountModal();
    expect(wrapper.find('[data-testid="ig-accent-home"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="ig-accent-away"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="ig-accent-mt"]').exists()).toBe(true);
  });

  it('defaults to auto when the viewer has no team in the match', () => {
    const wrapper = mountModal({ viewerTeamId: null });
    expect(wrapper.vm.accentPreference).toBe('auto');
  });

  it("defaults to the viewer's own club when they are the away team", () => {
    // The reported case: an IFA player looking at Red Bulls vs IFA should
    // get IFA's colors without touching the picker, even though the home
    // club would win the automatic resolution.
    const wrapper = mountModal({ viewerTeamId: 2 });
    expect(wrapper.vm.accentPreference).toBe('away');
  });

  it("defaults to the viewer's own club when they are the home team", () => {
    const wrapper = mountModal({ viewerTeamId: 1 });
    expect(wrapper.vm.accentPreference).toBe('home');
  });

  it('ignores a viewer team that is not playing in this match', () => {
    const wrapper = mountModal({ viewerTeamId: 999 });
    expect(wrapper.vm.accentPreference).toBe('auto');
  });

  it('disables a club whose color is the seeded placeholder gray', () => {
    const wrapper = mountModal({
      match: createMockMatch({
        home_team_club: { logo_url: null, primary_color: '#6B7280' },
      }),
    });
    const home = wrapper.find('[data-testid="ig-accent-home"]');
    expect(home.attributes('disabled')).toBeDefined();
    expect(wrapper.find('[data-testid="ig-accent-note"]').text()).toBeTruthy();
  });

  it('disables a club whose color is too dark to see on the card', () => {
    const wrapper = mountModal({
      match: createMockMatch({
        away_team_club: { logo_url: null, primary_color: '#000000' },
      }),
    });
    expect(
      wrapper.find('[data-testid="ig-accent-away"]').attributes('disabled')
    ).toBeDefined();
  });

  it('does not preselect the viewer club when that club is unusable', () => {
    // Falling back to auto is better than showing "IFA" selected while the
    // card renders a different color.
    const wrapper = mountModal({
      viewerTeamId: 1,
      match: createMockMatch({
        home_team_club: { logo_url: null, primary_color: '#6B7280' },
      }),
    });
    expect(wrapper.vm.accentPreference).toBe('auto');
  });

  it("defaults to the viewer's club when they have no team (club fan)", () => {
    // A club fan has club_id but no team_id, so team matching cannot help.
    const wrapper = mountModal({
      viewerTeamId: null,
      viewerClubId: 20,
      match: createMockMatch({
        home_team_club: { id: 10, logo_url: null, primary_color: '#B22222' },
        away_team_club: { id: 20, logo_url: null, primary_color: '#B38B00' },
      }),
    });
    expect(wrapper.vm.accentPreference).toBe('away');
  });

  it('prefers the team claim over the club claim', () => {
    // Team is the more specific affiliation; if the two ever disagree the
    // team the viewer actually plays for should win.
    const wrapper = mountModal({
      viewerTeamId: 1,
      viewerClubId: 20,
      match: createMockMatch({
        home_team_id: 1,
        away_team_id: 2,
        home_team_club: { id: 10, logo_url: null, primary_color: '#B22222' },
        away_team_club: { id: 20, logo_url: null, primary_color: '#B38B00' },
      }),
    });
    expect(wrapper.vm.accentPreference).toBe('home');
  });

  describe('match of the week (SB-1010)', () => {
    it('does not offer the MOTW card for an ordinary fixture', () => {
      // A "Match of the Week" frame around a match that is not the pick is a
      // graphic claiming something untrue.
      const wrapper = mountModal();

      expect(wrapper.find('[data-testid="ig-template-motw"]').exists()).toBe(
        false
      );
    });

    it('offers it, and opens on it, for the actual pick', () => {
      const wrapper = mountModal({ isMotw: true });

      const option = wrapper.find('[data-testid="ig-template-motw"]');
      expect(option.exists()).toBe(true);
      expect(option.attributes('aria-checked')).toBe('true');
    });

    it('lets the admin switch to another template anyway', async () => {
      const wrapper = mountModal({ isMotw: true });

      await wrapper
        .find('[data-testid="ig-template-stadium"]')
        .trigger('click');

      expect(
        wrapper
          .find('[data-testid="ig-template-stadium"]')
          .attributes('aria-checked')
      ).toBe('true');
    });
  });
});

describe('IgShareModal — Fest Story (SB-1883)', () => {
  const festMatch = () =>
    createMockMatch({
      tournament_name: '2026 MLS NEXT Fest',
      tournament_round: 'group_stage',
      tournament_location: 'Mesa, Arizona',
    });

  beforeEach(async () => {
    mockAuthStore = createMockAuthStore();
    const html2canvas = (await import('html2canvas')).default;
    html2canvas.mockClear();
  });

  it('is not offered for a match outside the Fest', () => {
    const wrapper = mountModal({
      match: createMockMatch({
        tournament_name: '2026 MLS NEXT Cup',
        tournament_round: 'quarterfinal',
      }),
    });
    expect(wrapper.find('[data-testid="ig-template-fest"]').exists()).toBe(
      false
    );
    expect(mockAuthStore.apiRequest).not.toHaveBeenCalled();
  });

  it('is offered, and opens first, for a Fest match', () => {
    const wrapper = mountModal({ match: festMatch() });
    const option = wrapper.find('[data-testid="ig-template-fest"]');
    expect(option.exists()).toBe(true);
    expect(option.attributes('aria-checked')).toBe('true');
    expect(wrapper.find('[data-testid="ig-hint"]').text()).toContain(
      '1080×1920'
    );
  });

  it('leaves the MOTW card first when the Fest match is the pick', () => {
    const wrapper = mountModal({ match: festMatch(), isMotw: true });
    expect(
      wrapper
        .find('[data-testid="ig-template-motw"]')
        .attributes('aria-checked')
    ).toBe('true');
  });

  it('fetches the matchup once and hands it to the card', async () => {
    const matchup = {
      home: { dossier: { conferences: [], form: [], error: null }, badges: [] },
      away: { dossier: { conferences: [], form: [], error: null }, badges: [] },
    };
    mockAuthStore.apiRequest = vi.fn(() => Promise.resolve(matchup));
    const wrapper = mountModal({ match: festMatch() });
    await flushPromises();

    expect(mockAuthStore.apiRequest).toHaveBeenCalledTimes(1);
    expect(mockAuthStore.apiRequest.mock.calls[0][0]).toBe(
      'http://localhost:8000/api/matches/1/matchup'
    );
    const card = wrapper.findComponent({ name: 'IgFest' });
    expect(card.props('matchup')).toEqual(matchup);
  });

  it('renders the card without stats when the matchup request fails', async () => {
    mockAuthStore.apiRequest = vi.fn(() => Promise.reject(new Error('500')));
    const wrapper = mountModal({ match: festMatch() });
    await flushPromises();

    expect(wrapper.find('[data-template="fest"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="ig-upload-error"]').exists()).toBe(
      false
    );
    expect(wrapper.findComponent({ name: 'IgFest' }).props('matchup')).toBe(
      null
    );
  });

  it('captures the Fest Story at 1080×1920', async () => {
    const html2canvas = (await import('html2canvas')).default;
    const wrapper = mountModal({ match: festMatch(), canPersistPhoto: false });
    await flushPromises();

    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();

    expect(html2canvas).toHaveBeenCalledTimes(1);
    expect(html2canvas.mock.calls[0][1]).toMatchObject({
      width: 1080,
      height: 1920,
      windowWidth: 1080,
      windowHeight: 1920,
    });
  });

  it('captures the Fest Post square', async () => {
    const html2canvas = (await import('html2canvas')).default;
    const wrapper = mountModal({ match: festMatch(), canPersistPhoto: false });
    await flushPromises();
    await wrapper
      .find('[data-testid="ig-template-fest-post"]')
      .trigger('click');

    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();

    expect(html2canvas.mock.calls[0][1]).toMatchObject({
      width: 1080,
      height: 1080,
    });
    expect(wrapper.find('[data-testid="ig-hint"]').text()).toContain(
      '1080×1080'
    );
  });

  it('offers only the Fest family for a Fest match (SB-1893)', () => {
    const wrapper = mountModal({ match: festMatch() });
    const offered = wrapper
      .findAll('[data-testid^="ig-template-"]')
      .map(b => b.attributes('data-testid'))
      .filter(id => id !== 'ig-template-picker');
    expect(offered).toEqual([
      'ig-template-fest',
      'ig-template-fest-photo',
      'ig-template-fest-post',
      'ig-template-fest-schedule',
      'ig-template-fest-schedule-story',
    ]);
  });

  it('hides the team-color picker on Fest cards', async () => {
    const wrapper = mountModal({ match: festMatch() });
    expect(wrapper.find('[data-testid="ig-accent-picker"]').exists()).toBe(
      false
    );
  });

  it('offers no Fest template outside the Fest', () => {
    const wrapper = mountModal({
      match: createMockMatch({ tournament_name: '2026 MLS NEXT Cup' }),
    });
    for (const t of [
      'fest',
      'fest-photo',
      'fest-post',
      'fest-schedule',
      'fest-schedule-story',
    ]) {
      expect(wrapper.find(`[data-testid="ig-template-${t}"]`).exists()).toBe(
        false
      );
    }
    expect(wrapper.find('[data-testid="ig-template-overlay"]').exists()).toBe(
      true
    );
  });

  it('Fest Photo asks for a photo and captures at 1080×1920', async () => {
    const html2canvas = (await import('html2canvas')).default;
    const wrapper = mountModal({ match: festMatch(), canPersistPhoto: false });
    await flushPromises();
    expect(wrapper.find('[data-testid="ig-photo-hint"]').exists()).toBe(false);
    await wrapper
      .find('[data-testid="ig-template-fest-photo"]')
      .trigger('click');
    expect(wrapper.find('[data-testid="ig-photo-hint"]').exists()).toBe(true);
    expect(wrapper.find('[data-template="fest-photo"]').exists()).toBe(true);

    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();
    expect(html2canvas.mock.calls[0][1]).toMatchObject({
      width: 1080,
      height: 1920,
    });
  });
});

describe('IgShareModal — Fest Team Schedule (SB-1917)', () => {
  const festMatch = () =>
    createMockMatch({
      tournament_id: 9,
      tournament_name: '2026 MLS NEXT Fest',
      tournament_round: 'group_stage',
      tournament_location: 'Mesa, Arizona',
      age_group_name: 'U15',
    });
  const team = (id, name) => ({ id, name });
  const row = (id, home, away, kickoff, extra = {}) => ({
    id,
    match_date: kickoff.slice(0, 10),
    scheduled_kickoff: kickoff,
    match_status: 'scheduled',
    home_score: null,
    away_score: null,
    tournament_group: 'Showcase · Group 4',
    tournament_round: 'group_stage',
    location: 'Arizona Athletic Grounds - Field 7',
    home_team: home,
    away_team: away,
    home_team_club: null,
    away_team_club: null,
    ...extra,
  });
  const blue = team(1, 'Blue Stars U14');
  const red = team(2, 'Red Hawks U14');
  const gold = team(3, 'Gold FC');

  // Routes the modal's requests: matchup, team schedules, group, events.
  const api = ({ schedules, group = [], events = {} }) =>
    vi.fn(url => {
      if (url.endsWith('/matchup')) return Promise.resolve(null);
      const ev = url.match(/matches\/(\d+)\/live\/events/);
      if (ev) return Promise.resolve(events[ev[1]] || []);
      const q = new URL(url).searchParams;
      if (q.get('group')) return Promise.resolve({ matches: group });
      return Promise.resolve({ matches: schedules[q.get('team_id')] || [] });
    });

  const open = async (apiRequest, props = {}) => {
    mockAuthStore.apiRequest = apiRequest;
    const wrapper = mountModal({
      match: festMatch(),
      canPersistPhoto: false,
      ...props,
    });
    await flushPromises();
    await wrapper
      .find('[data-testid="ig-template-fest-schedule"]')
      .trigger('click');
    await flushPromises();
    return wrapper;
  };
  const scheduleCalls = fn =>
    fn.mock.calls
      .map(c => c[0])
      .filter(u => u.includes('/api/tournaments/9/matches'));

  beforeEach(async () => {
    mockAuthStore = createMockAuthStore();
    (await import('html2canvas')).default.mockClear();
  });

  it('loads the home team schedule at the match age group', async () => {
    const fn = api({
      schedules: { 1: [row(1, blue, red, '2026-12-08T22:15:00Z')] },
    });
    const wrapper = await open(fn);
    const [url] = scheduleCalls(fn);
    const q = new URL(url).searchParams;
    expect(q.get('team_id')).toBe('1');
    expect(q.get('age_group_id')).toBe('3');
    const card = wrapper.find(
      '.ig-capture-host [data-template="fest-schedule"]'
    );
    expect(card.attributes('data-phase')).toBe('preview');
    expect(card.findAll('[data-testid="fs-row"]')).toHaveLength(1);
  });

  it('switches to the away team and loads its schedule', async () => {
    const fn = api({
      schedules: {
        1: [row(1, blue, red, '2026-12-08T22:15:00Z')],
        2: [
          row(1, blue, red, '2026-12-08T22:15:00Z'),
          row(5, red, gold, '2026-12-09T18:00:00Z'),
        ],
      },
    });
    const wrapper = await open(fn);
    await wrapper
      .find('[data-testid="ig-schedule-team-away"]')
      .trigger('click');
    await flushPromises();
    expect(new URL(scheduleCalls(fn)[1]).searchParams.get('team_id')).toBe('2');
    expect(
      wrapper.findAll('.ig-capture-host [data-testid="fs-row"]')
    ).toHaveLength(2);
  });

  it('opens on the viewer team when it is the away side', async () => {
    const fn = api({ schedules: { 2: [] } });
    const wrapper = await open(fn, { viewerTeamId: 2 });
    expect(
      wrapper
        .find('[data-testid="ig-schedule-team-away"]')
        .attributes('aria-checked')
    ).toBe('true');
  });

  it('fetches the group and goal events only for a recap', async () => {
    const done = (m, hs, as) => ({
      ...m,
      match_status: 'completed',
      home_score: hs,
      away_score: as,
    });
    const schedule = [
      done(row(1, blue, red, '2026-12-08T22:15:00Z'), 2, 0),
      done(row(4, gold, blue, '2026-12-09T18:00:00Z'), 1, 1),
    ];
    const fn = api({
      schedules: { 1: schedule },
      group: [
        ...schedule,
        done(row(6, red, gold, '2026-12-10T18:00:00Z'), 0, 1),
      ],
      events: {
        1: [
          {
            id: 1,
            event_type: 'goal',
            team_id: 1,
            player_id: 9,
            player_name: 'Avery',
          },
        ],
      },
    });
    const wrapper = await open(fn);
    const card = wrapper.find(
      '.ig-capture-host [data-template="fest-schedule"]'
    );
    expect(card.attributes('data-phase')).toBe('recap');
    expect(card.find('[data-testid="fs-finish"]').text()).toContain('1st');
    expect(card.find('[data-testid="fs-scorers"]').text()).toContain('Avery 1');
    expect(
      fn.mock.calls.filter(c => c[0].includes('/live/events'))
    ).toHaveLength(2);
  });

  it('leaves scorers out when no goals were logged', async () => {
    const done = {
      ...row(1, blue, red, '2026-12-08T22:15:00Z'),
      match_status: 'completed',
      home_score: 1,
      away_score: 0,
    };
    const wrapper = await open(api({ schedules: { 1: [done] } }));
    expect(
      wrapper.find('.ig-capture-host [data-testid="fs-scorers"]').exists()
    ).toBe(false);
  });

  it('says so and blocks the download when the schedule fails', async () => {
    const fn = vi.fn(url =>
      url.endsWith('/matchup')
        ? Promise.resolve(null)
        : Promise.reject(new Error('500'))
    );
    const wrapper = await open(fn);
    expect(wrapper.find('[data-testid="ig-schedule-status"]').text()).toContain(
      "Couldn't load"
    );
    expect(
      wrapper.find('[data-testid="ig-download-button"]').attributes('disabled')
    ).toBeDefined();
  });

  it('captures the Schedule Post at 1080×1350 and the Story at 1080×1920', async () => {
    const html2canvas = (await import('html2canvas')).default;
    const fn = api({
      schedules: { 1: [row(1, blue, red, '2026-12-08T22:15:00Z')] },
    });
    const wrapper = await open(fn);
    expect(wrapper.find('[data-testid="ig-hint"]').text()).toContain(
      '1080×1350'
    );
    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();
    expect(html2canvas.mock.calls[0][1]).toMatchObject({
      width: 1080,
      height: 1350,
    });

    await wrapper
      .find('[data-testid="ig-template-fest-schedule-story"]')
      .trigger('click');
    await flushPromises();
    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();
    expect(html2canvas.mock.calls[1][1]).toMatchObject({
      width: 1080,
      height: 1920,
    });
  });

  it('hides the photo picker and the preview/result toggle', async () => {
    const wrapper = await open(api({ schedules: { 1: [] } }), {
      match: {
        ...festMatch(),
        match_status: 'completed',
        home_score: 1,
        away_score: 0,
      },
    });
    expect(wrapper.find('[data-testid="ig-file-picker"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="ig-mode-preview"]').exists()).toBe(
      false
    );
  });
});

describe("IgShareModal — Team's Path (SB-1918)", () => {
  const gaCupMatch = () =>
    createMockMatch({
      tournament_id: 1,
      tournament_name: '2026 Generation adidas Cup',
      tournament_round: 'round_of_16',
      tournament_group: 'Premier Playoff',
      tournament_location: 'Bradenton, FL',
      age_group_name: 'U15',
    });
  const blue = { id: 1, name: 'Blue Stars U14' };
  const red = { id: 2, name: 'Red Hawks U14' };
  const row = (id, round, group, score) => ({
    id,
    match_date: '2026-03-28',
    scheduled_kickoff: `2026-03-${20 + id}T15:00:00Z`,
    match_status: score ? 'completed' : 'scheduled',
    home_score: score ? score[0] : null,
    away_score: score ? score[1] : null,
    home_penalty_score: null,
    away_penalty_score: null,
    tournament_round: round,
    tournament_group: group,
    location: null,
    home_team: blue,
    away_team: red,
    home_team_club: null,
    away_team_club: null,
  });

  beforeEach(async () => {
    mockAuthStore = createMockAuthStore();
    (await import('html2canvas')).default.mockClear();
  });

  const open = async apiRequest => {
    mockAuthStore.apiRequest = apiRequest;
    const wrapper = mountModal({ match: gaCupMatch(), canPersistPhoto: false });
    await flushPromises();
    await wrapper
      .find('[data-testid="ig-template-team-path"]')
      .trigger('click');
    await flushPromises();
    return wrapper;
  };

  it('is offered on a knockout tournament match, not on a league match', () => {
    expect(
      mountModal({ match: gaCupMatch() })
        .find('[data-testid="ig-template-team-path"]')
        .exists()
    ).toBe(true);
    expect(
      mountModal({ match: createMockMatch() })
        .find('[data-testid="ig-template-team-path"]')
        .exists()
    ).toBe(false);
  });

  it('loads the team matches and draws its path', async () => {
    const fn = vi.fn(() =>
      Promise.resolve({
        matches: [
          row(1, 'group_stage', 'Group C', [2, 0]),
          row(2, 'round_of_16', 'Premier Playoff', [0, 1]),
        ],
      })
    );
    const wrapper = await open(fn);
    const q = new URL(fn.mock.calls.at(-1)[0]).searchParams;
    expect(q.get('team_id')).toBe('1');
    expect(q.get('age_group_id')).toBe('3');
    const card = wrapper.find('.ig-capture-host [data-template="team-path"]');
    expect(card.attributes('data-outcome')).toBe('out');
    expect(card.find('[data-testid="tp-banner"]').text()).toBe(
      'OUT IN THE ROUND OF 16'
    );
    expect(card.text()).toContain('2026 Generation adidas Cup');
  });

  it('says so when the team has no matches in the tournament', async () => {
    const wrapper = await open(vi.fn(() => Promise.resolve({ matches: [] })));
    expect(wrapper.find('[data-testid="ig-schedule-status"]').text()).toContain(
      'No matches found'
    );
    expect(
      wrapper.find('[data-testid="ig-download-button"]').attributes('disabled')
    ).toBeDefined();
  });

  it('captures the post at 1080×1350 and the Story at 1080×1920', async () => {
    const html2canvas = (await import('html2canvas')).default;
    const wrapper = await open(
      vi.fn(() =>
        Promise.resolve({ matches: [row(2, 'round_of_16', 'P', [2, 0])] })
      )
    );
    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();
    expect(html2canvas.mock.calls[0][1]).toMatchObject({ height: 1350 });
    await wrapper
      .find('[data-testid="ig-template-team-path-story"]')
      .trigger('click');
    await flushPromises();
    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();
    expect(html2canvas.mock.calls[1][1]).toMatchObject({ height: 1920 });
  });
});

describe('IgShareModal — getting the PNG off an iPhone (SB-1923)', () => {
  let share;

  // A phone whose browser can share files: what iPhone Safari reports.
  const asPhone = () => {
    share = vi.fn(() => Promise.resolve());
    Object.defineProperty(globalThis.navigator, 'canShare', {
      value: () => true,
      configurable: true,
    });
    Object.defineProperty(globalThis.navigator, 'share', {
      value: share,
      configurable: true,
    });
    window.matchMedia = vi.fn(q => ({ matches: q === '(pointer: coarse)' }));
  };

  beforeEach(() => {
    mockAuthStore = createMockAuthStore();
    URL.revokeObjectURL.mockClear();
  });

  afterEach(() => {
    delete globalThis.navigator.canShare;
    delete globalThis.navigator.share;
    delete window.matchMedia;
    vi.useRealTimers();
  });

  it('desktop: downloads, and keeps the blob URL alive past the click', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout'] });
    const wrapper = mountModal();
    const button = wrapper.find('[data-testid="ig-download-button"]');
    expect(button.text()).toBe('Download PNG');

    await button.trigger('click');
    await flushPromises();

    // Revoking straight after click() cancels the download on iPhone Safari.
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    vi.runAllTimers();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:fake/url');
  });

  it('phone: opens the share sheet with the PNG instead of downloading', async () => {
    asPhone();
    const wrapper = mountModal();
    const button = wrapper.find('[data-testid="ig-download-button"]');
    expect(button.text()).toBe('Save image');

    await button.trigger('click');
    await flushPromises();

    expect(share).toHaveBeenCalledTimes(1);
    const [file] = share.mock.calls[0][0].files;
    expect(file.type).toBe('image/png');
    expect(file.name).toMatch(/^match-1-.*\.png$/);
    expect(URL.createObjectURL).not.toHaveBeenCalledWith(file);
  });

  it('phone: when Safari says the tap is too old, a second tap shares the same card', async () => {
    asPhone();
    const tooLate = Object.assign(new Error('gesture'), {
      name: 'NotAllowedError',
    });
    share.mockImplementationOnce(() => Promise.reject(tooLate));
    const html2canvas = (await import('html2canvas')).default;
    html2canvas.mockClear();

    const wrapper = mountModal();
    const button = wrapper.find('[data-testid="ig-download-button"]');
    await button.trigger('click');
    await flushPromises();

    expect(button.text()).toBe('Ready — tap to save');
    expect(wrapper.find('[data-testid="ig-upload-error"]').exists()).toBe(
      false
    );

    await button.trigger('click');
    await flushPromises();

    // Not redrawn: the share runs inside the second tap.
    expect(html2canvas).toHaveBeenCalledTimes(1);
    expect(share).toHaveBeenCalledTimes(2);
    expect(share.mock.calls[1][0].files[0]).toBe(
      share.mock.calls[0][0].files[0]
    );
    expect(button.text()).toBe('Save image');
  });

  it('phone: closing the share sheet is not an error', async () => {
    asPhone();
    share.mockImplementationOnce(() =>
      Promise.reject(Object.assign(new Error('x'), { name: 'AbortError' }))
    );
    const wrapper = mountModal();
    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();

    expect(wrapper.find('[data-testid="ig-upload-error"]').exists()).toBe(
      false
    );
    expect(wrapper.find('[data-testid="ig-download-button"]').text()).toBe(
      'Save image'
    );
  });

  it('copy hands the clipboard a promise, inside the tap', async () => {
    let item;
    const write = vi.fn(items => {
      item = items[0];
      return Promise.resolve();
    });
    Object.defineProperty(globalThis.navigator, 'clipboard', {
      value: { write },
      configurable: true,
    });
    globalThis.ClipboardItem = class {
      constructor(data) {
        this.data = data;
      }
    };
    const wrapper = mountModal();
    await wrapper.find('[data-testid="ig-copy-button"]').trigger('click');

    // write() was called before the card finished drawing.
    expect(write).toHaveBeenCalledTimes(1);
    expect(item.data['image/png']).toBeInstanceOf(Promise);
    const blob = await item.data['image/png'];
    expect(blob.type).toBe('image/png');
    await flushPromises();
    expect(wrapper.find('[data-testid="ig-copy-button"]').text()).toBe(
      'Copied!'
    );
  });
});

describe('IgShareModal — Fest Match of the Day (SB-1930)', () => {
  const festMatch = (over = {}) =>
    createMockMatch({
      id: 501,
      tournament_id: 9,
      tournament_name: '2026 MLS NEXT Fest',
      tournament_round: 'group_stage',
      tournament_location: 'Mesa, Arizona',
      match_date: '2026-12-02',
      ...over,
    });
  const pick = matchId => ({
    match_date: '2026-12-02',
    age_group: 'U14',
    stage_label: 'Showcase',
    blurb: 'The pick.',
    reasons: [{ text: 'A reason' }],
    match: { id: matchId },
  });
  // Routes the modal's requests: matchup, and the day's MOTD picks.
  const api = picks =>
    vi.fn(url => {
      if (url.includes('/motd')) return Promise.resolve({ picks });
      return Promise.resolve(null);
    });
  const offered = wrapper =>
    wrapper.find('[data-testid="ig-template-fest-motd"]').exists();

  beforeEach(async () => {
    mockAuthStore = createMockAuthStore();
    (await import('html2canvas')).default.mockClear();
  });

  it("looks up the day's picks for the match's tournament and date", async () => {
    mockAuthStore.apiRequest = api([]);
    mountModal({ match: festMatch() });
    await flushPromises();
    const urls = mockAuthStore.apiRequest.mock.calls.map(c => c[0]);
    expect(urls).toContain(
      'http://localhost:8000/api/tournaments/9/motd?date=2026-12-02'
    );
  });

  it('is offered, and opens first, when the match is the pick', async () => {
    mockAuthStore.apiRequest = api([pick(7), pick(501)]);
    const wrapper = mountModal({ match: festMatch() });
    await flushPromises();

    const option = wrapper.find('[data-testid="ig-template-fest-motd"]');
    expect(option.exists()).toBe(true);
    expect(option.attributes('aria-checked')).toBe('true');
    const card = wrapper.findComponent({ name: 'IgFestMotd' });
    expect(card.props('motd').match.id).toBe(501);
    expect(wrapper.find('[data-testid="ig-hint"]').text()).toContain(
      '1080×1920'
    );
  });

  it('is not offered when another match is the pick', async () => {
    mockAuthStore.apiRequest = api([pick(7)]);
    const wrapper = mountModal({ match: festMatch() });
    await flushPromises();
    expect(offered(wrapper)).toBe(false);
    expect(
      wrapper
        .find('[data-testid="ig-template-fest"]')
        .attributes('aria-checked')
    ).toBe('true');
  });

  it('is not offered when the picks cannot be read', async () => {
    mockAuthStore.apiRequest = vi.fn(url =>
      url.includes('/motd')
        ? Promise.reject(new Error('500'))
        : Promise.resolve(null)
    );
    const wrapper = mountModal({ match: festMatch() });
    await flushPromises();
    expect(offered(wrapper)).toBe(false);
    expect(wrapper.find('[data-testid="ig-upload-error"]').exists()).toBe(
      false
    );
  });

  it('is never looked up outside the Fest', async () => {
    mockAuthStore.apiRequest = api([pick(501)]);
    const wrapper = mountModal({
      match: festMatch({ tournament_name: '2026 Generation adidas Cup' }),
    });
    await flushPromises();
    expect(offered(wrapper)).toBe(false);
    const urls = mockAuthStore.apiRequest.mock.calls.map(c => c[0]);
    expect(urls.some(u => u.includes('/motd'))).toBe(false);
  });

  it('does not swap the card out from under a template already chosen', async () => {
    let answer;
    mockAuthStore.apiRequest = vi.fn(url =>
      url.includes('/motd')
        ? new Promise(r => {
            answer = r;
          })
        : Promise.resolve(null)
    );
    const wrapper = mountModal({ match: festMatch() });
    await flushPromises();
    await wrapper
      .find('[data-testid="ig-template-fest-post"]')
      .trigger('click');
    answer({ picks: [pick(501)] });
    await flushPromises();

    expect(offered(wrapper)).toBe(true);
    expect(
      wrapper
        .find('[data-testid="ig-template-fest-post"]')
        .attributes('aria-checked')
    ).toBe('true');
  });

  it('captures the card at 1080×1920', async () => {
    const html2canvas = (await import('html2canvas')).default;
    mockAuthStore.apiRequest = api([pick(501)]);
    const wrapper = mountModal({ match: festMatch(), canPersistPhoto: false });
    await flushPromises();

    await wrapper.find('[data-testid="ig-download-button"]').trigger('click');
    await flushPromises();

    expect(html2canvas).toHaveBeenCalledTimes(1);
    expect(html2canvas.mock.calls[0][1]).toMatchObject({
      width: 1080,
      height: 1920,
      windowWidth: 1080,
      windowHeight: 1920,
    });
    expect(wrapper.find('[data-template="fest-motd"]').exists()).toBe(true);
  });
});
