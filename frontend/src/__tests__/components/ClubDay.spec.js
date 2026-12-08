/**
 * Club Day (SB-1953): the view and its Instagram card.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));

import TournamentClubDay from '@/components/TournamentClubDay.vue';
import IgFestSchedule from '@/components/ig/IgFestSchedule.vue';
import { clubDayRows, clubDaySchedule } from '@/utils/clubDay';

const IFA = { id: 44, name: 'IFA', logo_url: null };
let n = 1;
const match = (over = {}) => ({
  id: n++,
  match_date: '2026-12-02',
  scheduled_kickoff: `2026-12-02T${String(10 + (n % 10)).padStart(2, '0')}:00:00Z`,
  age_group: { id: 1, name: 'U15' },
  home_team: { id: 1, name: 'IFA' },
  away_team: { id: 2, name: 'Cedar Stars' },
  home_team_club: IFA,
  away_team_club: { id: 9, name: 'Cedar Stars', logo_url: null },
  match_status: 'scheduled',
  home_score: null,
  away_score: null,
  tournament_round: 'group_stage',
  stage_key: 'showcase',
  stage_label: 'Showcase',
  ...over,
});

const mountView = (props = {}) =>
  mount(TournamentClubDay, {
    props: { tournamentId: 9, club: IFA, day: '2026-12-02', ...props },
    global: { stubs: { IgClubDayModal: true, TournamentDayStrip: true } },
  });

describe('TournamentClubDay', () => {
  beforeEach(() => apiRequest.mockReset());

  it('asks for the club and the day, every age', async () => {
    apiRequest.mockResolvedValue({ matches: [] });
    mountView();
    await flushPromises();
    const url = apiRequest.mock.calls[0][0];
    expect(url).toContain('/api/tournaments/9/matches?');
    expect(url).toContain('club_id=44');
    expect(url).toContain('on_date=2026-12-02');
    expect(url).not.toContain('age_group_id');
  });

  it('an empty day says so, with nothing to share', async () => {
    apiRequest.mockResolvedValue({ matches: [] });
    const w = mountView();
    await flushPromises();
    expect(w.find('[data-testid="club-day-empty"]').text()).toBe(
      'No matches for IFA on WED DEC 2.'
    );
    expect(w.find('[data-testid="club-day-share"]').exists()).toBe(false);
  });

  it('lists the day without stage headers when there is one stage', async () => {
    apiRequest.mockResolvedValue({
      matches: [
        match(),
        match({ age_group: { id: 2, name: 'U17' }, status: 'x' }),
      ],
    });
    const w = mountView();
    await flushPromises();
    expect(w.findAll('[data-testid="club-day-row"]')).toHaveLength(2);
    expect(w.find('[data-testid="club-day-stage"]').exists()).toBe(false);
    expect(w.find('[data-testid="club-day-share"]').exists()).toBe(true);
    // SB-2085: one Share day button; posting lives inside its modal.
    expect(w.findComponent({ name: 'InstagramDayPost' }).exists()).toBe(false);
    expect(w.text()).not.toContain('Post to Instagram');
    // Unplayed: a kickoff, never 0–0.
    expect(w.find('[data-testid="club-day-status"]').text()).not.toContain('–');
  });

  it('heads each stage when the day has several, and shows finals', async () => {
    apiRequest.mockResolvedValue({
      matches: [
        match({ match_status: 'completed', home_score: 2, away_score: 1 }),
        match({ stage_key: 'ad_cup', stage_label: 'AD Cup' }),
      ],
    });
    const w = mountView();
    await flushPromises();
    expect(
      w.findAll('[data-testid="club-day-stage"]').map(h => h.text())
    ).toEqual(['Showcase', 'AD Cup']);
    expect(
      w.find('[data-status="final"] [data-testid="club-day-status"]').text()
    ).toBe('W 2–1');
  });

  it('names the club from its matches when the link carried only the id', async () => {
    apiRequest.mockResolvedValue({ matches: [match()] });
    const w = mountView({ club: { id: 44, name: '', logo_url: null } });
    await flushPromises();
    expect(w.find('[data-testid="club-day-chip"]').text()).toContain(
      'IFA · all teams'
    );
  });
});

describe('Club Day card (IgFestSchedule)', () => {
  const day = (count, over = {}) =>
    clubDayRows(
      Array.from({ length: count }, (_, i) =>
        match({
          scheduled_kickoff: `2026-12-02T${String(10 + i).padStart(2, '0')}:00:00Z`,
          ...over,
        })
      ),
      44
    );
  const card = rows =>
    mount(IgFestSchedule, {
      props: { schedule: clubDaySchedule(rows, IFA, '2026-12-02') },
    });

  it.each([
    [1, 1, false],
    [4, 4, false],
    [7, 7, false],
    [9, 7, true],
  ])('%i matches: %i rows, "more" line %s', (count, rows, more) => {
    const w = card(day(count));
    expect(w.findAll('[data-testid="fs-row"]')).toHaveLength(rows);
    expect(w.find('[data-testid="fs-more"]').exists()).toBe(more);
    if (more)
      expect(w.find('[data-testid="fs-more"]').text()).toContain(
        '+2 more matches'
      );
  });

  it('a preview shows each age where a date would be, and kickoffs', () => {
    const w = card(day(2));
    expect(
      w.find('[data-testid="ig-share-card"]').attributes('data-phase')
    ).toBe('preview');
    expect(w.find('.date').text()).toBe('U15');
    expect(w.find('.dow').exists()).toBe(false);
    expect(w.find('[data-testid="fs-record"]').exists()).toBe(false);
  });

  it('results show the club record', () => {
    const w = card(
      day(2, { match_status: 'completed', home_score: 3, away_score: 0 })
    );
    expect(
      w.find('[data-testid="ig-share-card"]').attributes('data-phase')
    ).toBe('recap');
    expect(w.find('[data-testid="fs-eyebrow"]').text()).toBe('Day results');
    expect(w.find('[data-testid="fs-record"]').text()).toContain('2-0-0');
  });
});
