/**
 * PasswordInput (SB-2080): show/hide, and a live count against the policy
 * floor so the rule is visible while typing, not only after a rejection.
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import PasswordInput from '@/components/PasswordInput.vue';
import { MIN_PASSWORD_LENGTH } from '@/constants/password';

const mountInput = (props = {}) =>
  mount(PasswordInput, { props: { id: 'pw', modelValue: '', ...props } });

describe('PasswordInput', () => {
  it('hides the password until asked, then shows it', async () => {
    const wrapper = mountInput({ modelValue: 'kestrel7' });
    const input = () => wrapper.find('[data-testid="password-input"]');
    const toggle = wrapper.find('[data-testid="password-input-toggle"]');

    expect(input().attributes('type')).toBe('password');
    expect(toggle.attributes('aria-label')).toBe('Show password');

    await toggle.trigger('click');
    expect(input().attributes('type')).toBe('text');
    expect(toggle.attributes('aria-label')).toBe('Hide password');
    expect(toggle.attributes('aria-pressed')).toBe('true');
  });

  it('is a button that never submits the form it sits in', () => {
    const toggle = mountInput().find('[data-testid="password-input-toggle"]');
    expect(toggle.attributes('type')).toBe('button');
  });

  it('counts towards the minimum while typing', () => {
    const wrapper = mountInput({ modelValue: 'abc', showPolicy: true });
    expect(wrapper.find('[data-testid="password-count"]').text()).toBe(
      `3 / ${MIN_PASSWORD_LENGTH}`
    );
  });

  it('marks the rule met at the minimum', () => {
    const wrapper = mountInput({
      modelValue: 'x'.repeat(MIN_PASSWORD_LENGTH),
      showPolicy: true,
    });
    const hint = wrapper.find('[data-testid="password-hint"]');
    expect(hint.classes()).toContain('password-input__policy--met');
    expect(wrapper.find('[data-testid="password-count"]').text()).toBe('✓');
  });

  it('ties the hint to the field for screen readers', () => {
    const wrapper = mountInput({ showPolicy: true });
    expect(
      wrapper
        .find('[data-testid="password-input"]')
        .attributes('aria-describedby')
    ).toBe('pw-hint');
    expect(wrapper.find('#pw-hint').exists()).toBe(true);
  });

  it('shows no rule and no count at login', () => {
    const wrapper = mountInput();
    expect(wrapper.find('[data-testid="password-hint"]').exists()).toBe(false);
    expect(
      wrapper
        .find('[data-testid="password-input"]')
        .attributes('aria-describedby')
    ).toBeUndefined();
  });

  it('emits what is typed', async () => {
    const wrapper = mountInput();
    await wrapper.find('[data-testid="password-input"]').setValue('hello');
    expect(wrapper.emitted('update:modelValue').at(-1)).toEqual(['hello']);
  });
});
