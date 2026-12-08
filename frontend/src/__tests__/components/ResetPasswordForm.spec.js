/**
 * ResetPasswordForm: the same floor as signup, checked by the form so the
 * reason shows inline rather than in a browser tooltip (SB-2080).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));

import ResetPasswordForm from '@/components/ResetPasswordForm.vue';

const fill = async (wrapper, password, confirm = password) => {
  await wrapper.find('[data-testid="rp-password-input"]').setValue(password);
  await wrapper.find('[data-testid="rp-confirm-input"]').setValue(confirm);
  await wrapper.find('form').trigger('submit');
  await flushPromises();
};

describe('ResetPasswordForm', () => {
  beforeEach(() => {
    mockAuthStore = {
      state: { loading: false, error: null },
      clearError: vi.fn(),
      setError: vi.fn(),
      resetPassword: vi.fn(() => Promise.resolve({ success: true })),
    };
  });

  const mountForm = () => mount(ResetPasswordForm, { props: { token: 'tok' } });

  it('states the rule on the new-password field', () => {
    const wrapper = mountForm();
    expect(wrapper.find('[data-testid="password-hint"]').text()).toContain(
      '8 characters'
    );
    const input = wrapper.find('[data-testid="rp-password-input"]');
    expect(input.attributes('minlength')).toBeUndefined();
    expect(input.attributes('autocomplete')).toBe('new-password');
  });

  it('refuses a short password without asking the server', async () => {
    const wrapper = mountForm();
    await fill(wrapper, 'short12');
    expect(mockAuthStore.resetPassword).not.toHaveBeenCalled();
    expect(mockAuthStore.setError).toHaveBeenCalledWith(
      expect.stringContaining('8 characters')
    );
  });

  it('refuses a mismatch', async () => {
    const wrapper = mountForm();
    await fill(wrapper, 'kestrel harbour', 'kestrel harbor');
    expect(mockAuthStore.resetPassword).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain('Passwords do not match.');
  });

  // Stops at the call: the success screen swaps a <template v-if> fragment
  // that happy-dom fails to unmount ('nextSibling' of null), with or
  // without this change.
  it('sends a compliant, matching password', async () => {
    mockAuthStore.resetPassword = vi.fn(() =>
      Promise.resolve({ success: false })
    );
    const wrapper = mountForm();
    await fill(wrapper, 'kestrel7');
    expect(mockAuthStore.resetPassword).toHaveBeenCalledWith('tok', 'kestrel7');
    expect(mockAuthStore.setError).not.toHaveBeenCalled();
  });
});
