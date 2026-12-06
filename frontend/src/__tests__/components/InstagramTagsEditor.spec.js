/**
 * SB-2037: the admin Instagram fields — own save, PATCH only, leagues no handle.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

const apiRequest = vi.fn();
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ apiRequest }) }));

import InstagramTagsEditor from '@/components/admin/InstagramTagsEditor.vue';

describe('InstagramTagsEditor', () => {
  beforeEach(() => apiRequest.mockReset());

  it('loads, then saves handle and hashtags with a PATCH', async () => {
    apiRequest.mockResolvedValueOnce({
      id: 1,
      instagram_handle: null,
      instagram_hashtags: ['ifanewengland'],
    });
    const w = mount(InstagramTagsEditor, {
      props: { kind: 'clubs', entityId: 1 },
    });
    await flushPromises();
    expect(apiRequest.mock.calls[0][0]).toContain(
      '/api/admin/clubs/1/instagram'
    );
    expect(
      w.find('[data-testid="instagram-hashtags-input"]').element.value
    ).toBe('ifanewengland');

    apiRequest.mockResolvedValueOnce({
      id: 1,
      instagram_handle: 'ifanewengland',
      instagram_hashtags: ['ifanewengland', 'ifa'],
    });
    await w
      .find('[data-testid="instagram-handle-input"]')
      .setValue('@ifanewengland');
    await w
      .find('[data-testid="instagram-hashtags-input"]')
      .setValue('ifanewengland, #ifa');
    await w.find('[data-testid="instagram-save"]').trigger('click');
    await flushPromises();

    const [url, opts] = apiRequest.mock.calls[1];
    expect(url).toContain('/api/admin/clubs/1/instagram');
    expect(opts.method).toBe('PATCH');
    expect(JSON.parse(opts.body)).toEqual({
      instagram_handle: '@ifanewengland',
      instagram_hashtags: 'ifanewengland, #ifa',
    });
    expect(w.find('[data-testid="instagram-saved"]').exists()).toBe(true);
  });

  it('a league has hashtags only, and never sends a handle', async () => {
    apiRequest.mockResolvedValue({ id: 1, instagram_hashtags: null });
    const w = mount(InstagramTagsEditor, {
      props: { kind: 'leagues', entityId: 1 },
    });
    await flushPromises();
    expect(w.find('[data-testid="instagram-handle-input"]').exists()).toBe(
      false
    );
    await w.find('[data-testid="instagram-save"]').trigger('click');
    await flushPromises();
    expect(JSON.parse(apiRequest.mock.calls[1][1].body)).toEqual({
      instagram_hashtags: '',
    });
  });

  it('a team says which club handle it falls back to', async () => {
    apiRequest.mockResolvedValue({
      id: 10,
      instagram_handle: null,
      instagram_hashtags: [],
      club: {
        name: 'IFA',
        instagram_handle: 'ifanewengland',
        instagram_hashtags: ['ifanewengland'],
      },
    });
    const w = mount(InstagramTagsEditor, {
      props: { kind: 'teams', entityId: 10 },
    });
    await flushPromises();
    expect(w.find('[data-testid="instagram-club-fallback"]').text()).toContain(
      "IFA's @ifanewengland"
    );
  });

  it('shows the API reason when a save is refused', async () => {
    apiRequest
      .mockResolvedValueOnce({ id: 1, instagram_hashtags: [] })
      .mockRejectedValueOnce(
        new Error("Hashtag 'mls-next': letters, digits or '_' only")
      );
    const w = mount(InstagramTagsEditor, {
      props: { kind: 'clubs', entityId: 1 },
    });
    await flushPromises();
    await w.find('[data-testid="instagram-save"]').trigger('click');
    await flushPromises();
    expect(w.find('[data-testid="instagram-error"]').text()).toContain(
      'letters, digits'
    );
  });
});
