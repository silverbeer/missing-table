/**
 * The admin lists somebody adds to, edits and deletes from (SB-2253). Every
 * one works through `useAdminRecords`; divisions stand in for them here.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import AdminClubs from '@/components/admin/AdminClubs.vue';
import AdminDivisions from '@/components/admin/AdminDivisions.vue';
import { answer, dismiss, messages } from '@/composables/useMessages';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));
vi.mock('@/config/api', () => ({ getApiBaseUrl: () => '' }));

const DIVISION = { id: 4, name: 'Northeast', league_id: 1, description: null };

let answers;
const open = async (component = AdminDivisions) => {
  const wrapper = mount(component, { global: { stubs: { teleport: true } } });
  await flushPromises();
  return wrapper;
};
const button = (wrapper, text) =>
  wrapper.findAll('button').find(b => b.text() === text);
const sent = method =>
  apiRequest.mock.calls.filter(([, opts]) => opts?.method === method);

beforeEach(() => {
  answers = {
    '/api/divisions': [DIVISION],
    '/api/teams': [],
    '/api/leagues': [{ id: 1, name: 'Homegrown' }],
  };
  apiRequest.mockReset().mockImplementation((url, opts) => {
    const reply = opts?.method ? {} : answers[url];
    return reply instanceof Error
      ? Promise.reject(reply)
      : Promise.resolve(reply);
  });
});
afterEach(() => {
  answer(false);
  dismiss();
});

describe('an admin list', () => {
  it('can be added to when it is empty', async () => {
    answers['/api/divisions'] = [];
    const wrapper = await open();
    expect(wrapper.text()).toContain('No divisions yet');
    await button(wrapper, 'Add Division').trigger('click');
    await wrapper.find('#division-name').setValue('Central');
    await wrapper.find('#division-league').setValue('1');
    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(sent('POST')[0][0]).toBe('/api/divisions');
    expect(JSON.parse(sent('POST')[0][1].body)).toEqual({
      name: 'Central',
      description: '',
      league_id: 1,
    });
    expect(wrapper.find('form').exists()).toBe(false);
  });

  it('a refused save stays open, with the reason and what was typed', async () => {
    const wrapper = await open();
    await button(wrapper, 'Edit').trigger('click');
    await wrapper.find('#division-name').setValue('East');
    apiRequest.mockRejectedValueOnce(new Error('That name is taken'));
    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(sent('PUT')[0][0]).toBe('/api/divisions/4');
    expect(wrapper.find('[data-testid="record-error"]').text()).toBe(
      'That name is taken'
    );
    expect(wrapper.find('#division-name').element.value).toBe('East');
    expect(wrapper.findAll('tbody tr')).toHaveLength(1);
  });

  it('asks before it deletes', async () => {
    const wrapper = await open();
    await button(wrapper, 'Delete').trigger('click');
    expect(messages.question.message).toContain('Northeast');
    answer(false);
    await flushPromises();
    expect(sent('DELETE')).toHaveLength(0);

    await button(wrapper, 'Delete').trigger('click');
    answer(true);
    await flushPromises();
    expect(sent('DELETE')[0][0]).toBe('/api/divisions/4');
  });

  it('a refused delete leaves the list on screen', async () => {
    const wrapper = await open();
    await button(wrapper, 'Delete').trigger('click');
    apiRequest.mockRejectedValueOnce(new Error('In use'));
    answer(true);
    await flushPromises();
    expect(messages.notice).toEqual({ text: 'In use', tone: 'danger' });
    expect(wrapper.text()).toContain('Northeast');
  });

  it('when the teams cannot be counted: a dash, and no Delete', async () => {
    answers['/api/teams'] = new Error('down');
    const wrapper = await open();
    const cells = wrapper.findAll('tbody td').map(td => td.text());
    expect(cells[3]).toBe('—');
    expect(button(wrapper, 'Delete').attributes('disabled')).toBeDefined();
  });

  it('a failed load can be tried again', async () => {
    answers['/api/divisions'] = new Error('down');
    const wrapper = await open();
    expect(wrapper.find('[data-testid="admin-divisions-error"]').exists()).toBe(
      true
    );
    answers['/api/divisions'] = [DIVISION];
    await button(wrapper, 'Try again').trigger('click');
    await flushPromises();
    expect(wrapper.text()).toContain('Northeast');
  });
});

describe('a club logo', () => {
  it('goes first, and the club is saved with its address', async () => {
    answers['/api/clubs?include_teams=false'] = [
      { id: 7, name: 'IFA', city: 'Weymouth', team_count: 3 },
    ];
    answers['/api/admin/clubs/7/instagram'] = {};
    apiRequest.mockImplementation((url, opts) =>
      Promise.resolve(
        url.endsWith('/logo')
          ? { logo_url: 'https://x.test/7.png' }
          : opts?.method
            ? {}
            : answers[url]
      )
    );
    const wrapper = await open(AdminClubs);
    await button(wrapper, 'View Details').trigger('click');
    await flushPromises();
    const input = wrapper.find('[data-testid="logo-file"]');
    const file = new File(['x'], 'crest.png', { type: 'image/png' });
    Object.defineProperty(input.element, 'files', { value: [file] });
    await input.trigger('change');
    await wrapper.find('form').trigger('submit');
    await flushPromises();

    const [upload, put] = apiRequest.mock.calls.filter(([, o]) => o?.method);
    expect(upload[0]).toBe('/api/clubs/7/logo');
    expect(upload[1].body.get('file').name).toBe('crest.png');
    expect(put[0]).toBe('/api/clubs/7');
    expect(JSON.parse(put[1].body).logo_url).toBe('https://x.test/7.png');
  });
});
