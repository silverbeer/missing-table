/** Making and running a play-off bracket (SB-2264). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import AdminPlayoffs from '@/components/admin/AdminPlayoffs.vue';
import { answer, dismiss, messages } from '@/composables/useMessages';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => '' }));

const slot = (id, round, extra = {}) => ({
  id,
  round,
  bracket_tier: 'Gold Cup',
  bracket_position: id,
  match_id: 100 + id,
  match_status: 'scheduled',
  match_date: '2027-05-01',
  home_team_name: `Home ${id}`,
  away_team_name: `Away ${id}`,
  home_score: null,
  away_score: null,
  ...extra,
});

let bracket;
const open = async () => {
  const wrapper = mount(AdminPlayoffs, {
    global: { stubs: { teleport: true } },
  });
  await flushPromises();
  for (const name of ['League', 'Season', 'Age group'])
    await wrapper.find(`select[aria-label="${name}"]`).setValue('1');
  await flushPromises();
  return wrapper;
};
const button = (wrapper, text) =>
  wrapper.findAll('button').find(b => b.text() === text);
const sent = method =>
  apiRequest.mock.calls.filter(([, opts]) => opts?.method === method);

beforeEach(() => {
  bracket = [];
  apiRequest.mockReset().mockImplementation((url, opts) => {
    if (opts?.method) return Promise.resolve([]);
    if (url.startsWith('/api/playoffs/bracket'))
      return bracket instanceof Error
        ? Promise.reject(bracket)
        : Promise.resolve(bracket);
    if (url === '/api/divisions')
      return Promise.resolve([
        { id: 7, name: 'North', league_id: 1 },
        { id: 8, name: 'South', league_id: 1 },
        { id: 9, name: 'Elsewhere', league_id: 2 },
      ]);
    return Promise.resolve([{ id: 1, name: 'One' }]);
  });
});
afterEach(() => {
  answer(false);
  dismiss();
});

describe('AdminPlayoffs', () => {
  it('makes one from two divisions of the chosen league', async () => {
    const wrapper = await open();
    expect(wrapper.text()).not.toContain('Elsewhere');
    await wrapper.find('form').trigger('submit');
    await button(wrapper, 'Generate Bracket').trigger('click');
    await flushPromises();
    expect(JSON.parse(sent('POST')[0][1].body)).toMatchObject({
      league_id: 1,
      season_id: 1,
      age_group_id: 1,
      division_a_id: 7,
      division_b_id: 8,
      tiers: [
        { name: 'Gold Cup', start_position: 1, end_position: 4 },
        { name: 'Silver Cup', start_position: 5, end_position: 8 },
      ],
    });
  });

  it('a bracket that could not be read is not "no bracket"', async () => {
    bracket = new Error('down');
    const wrapper = await open();
    expect(wrapper.text()).toContain('down');
    expect(wrapper.find('form').exists()).toBe(false);
  });

  it('only a winner can be advanced, and never out of the final', async () => {
    const won = { match_status: 'completed', home_score: 2, away_score: 1 };
    bracket = [
      slot(1, 'quarterfinal', won),
      slot(2, 'quarterfinal', { ...won, away_score: 2 }),
      slot(3, 'semifinal'),
      slot(4, 'final', won),
    ];
    const wrapper = await open();
    const advance = wrapper
      .findAll('button')
      .filter(b => b.text() === 'Advance Winner');
    expect(advance).toHaveLength(1);
    await advance[0].trigger('click');
    await flushPromises();
    expect(JSON.parse(sent('POST')[0][1].body)).toEqual({ slot_id: 1 });
  });

  it('asks before it deletes the bracket', async () => {
    bracket = [slot(1, 'final')];
    const wrapper = await open();
    await button(wrapper, 'Reset Bracket').trigger('click');
    expect(messages.question.message).toContain('cannot be undone');
    answer(false);
    await flushPromises();
    expect(sent('DELETE')).toHaveLength(0);
  });

  it('a date that could not be saved says so on its card', async () => {
    bracket = [slot(1, 'final')];
    const wrapper = await open();
    const card = wrapper.find('[data-testid="bracket-slot-1"]');
    await button(card, 'Edit').trigger('click');
    apiRequest.mockRejectedValueOnce(new Error('Not allowed'));
    await card.find('form').trigger('submit');
    await flushPromises();
    expect(card.text()).toContain('Not allowed');
    expect(card.find('form').exists()).toBe(true);
  });
});
