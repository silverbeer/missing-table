<template>
  <div class="password-input">
    <div class="password-input__field">
      <input
        :id="id"
        :value="modelValue"
        :type="visible ? 'text' : 'password'"
        :required="required"
        :disabled="disabled"
        :placeholder="placeholder"
        :autocomplete="autocomplete"
        :aria-describedby="showPolicy ? `${id}-hint` : undefined"
        autocapitalize="off"
        autocorrect="off"
        spellcheck="false"
        :data-testid="testid"
        @input="$emit('update:modelValue', $event.target.value)"
      />
      <!--
        Show/hide (SB-2080). On a phone a mistyped 8+ character password is
        the commonest way to fail a signup and not know why.
      -->
      <button
        type="button"
        class="password-input__toggle"
        :aria-label="visible ? 'Hide password' : 'Show password'"
        :aria-pressed="visible"
        :disabled="disabled"
        :data-testid="`${testid}-toggle`"
        @click="visible = !visible"
      >
        {{ visible ? 'Hide' : 'Show' }}
      </button>
    </div>

    <!--
      The rule, stated before submit and tracked while typing (SB-1123,
      SB-2080). There is deliberately no native `minlength` on the input: the
      browser's tooltip blocked submit with a message that vanished on mobile,
      so an invitee's signup never reached the server and nothing said why.
      The form checks the length itself and shows its own error instead.
    -->
    <div
      v-if="showPolicy"
      :id="`${id}-hint`"
      class="password-input__policy"
      :class="{ 'password-input__policy--met': lengthMet }"
      data-testid="password-hint"
    >
      <span>{{ LENGTH_HINT }}</span>
      <span class="password-input__count" data-testid="password-count">
        {{ lengthMet ? '✓' : `${length} / ${MIN_PASSWORD_LENGTH}` }}
      </span>
    </div>
  </div>
</template>

<script>
import { ref, computed } from 'vue';
import { MIN_PASSWORD_LENGTH, LENGTH_HINT } from '@/constants/password';

export default {
  name: 'PasswordInput',
  props: {
    modelValue: { type: String, default: '' },
    id: { type: String, required: true },
    testid: { type: String, default: 'password-input' },
    placeholder: { type: String, default: '' },
    // new-password when one is being chosen, current-password at login:
    // what makes a password manager offer to generate and save one.
    autocomplete: { type: String, default: 'current-password' },
    required: { type: Boolean, default: true },
    disabled: { type: Boolean, default: false },
    // Signup and reset show the rule and a live count; login does not.
    showPolicy: { type: Boolean, default: false },
  },
  emits: ['update:modelValue'],
  setup(props) {
    const visible = ref(false);
    const length = computed(() => (props.modelValue || '').length);
    const lengthMet = computed(() => length.value >= MIN_PASSWORD_LENGTH);
    return { visible, length, lengthMet, MIN_PASSWORD_LENGTH, LENGTH_HINT };
  },
};
</script>

<style scoped>
.password-input__field {
  position: relative;
}

.password-input__field input {
  width: 100%;
  padding: 0.65rem 4.25rem 0.65rem 0.75rem;
  border: 1px solid rgb(var(--color-line));
  border-radius: 6px;
  font-size: 1rem;
  background: rgb(var(--color-surface-alt));
  color: rgb(var(--color-fg));
  box-sizing: border-box;
  transition:
    border-color 0.2s,
    box-shadow 0.2s;
}

.password-input__field input:focus {
  outline: none;
  border-color: #1e40af;
  box-shadow: 0 0 0 3px rgba(30, 64, 175, 0.15);
  background: rgb(var(--color-card));
}

.password-input__field input:disabled {
  color: rgb(var(--color-fg-muted));
  cursor: not-allowed;
}

/* 44px tall hit area: a thumb, not a cursor, presses this on a phone. */
.password-input__toggle {
  position: absolute;
  top: 50%;
  right: 0.25rem;
  transform: translateY(-50%);
  min-height: 44px;
  min-width: 44px;
  padding: 0 0.6rem;
  border: none;
  background: transparent;
  color: rgb(var(--color-fg-muted));
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
}

.password-input__toggle:focus-visible {
  outline: 2px solid #1e40af;
  border-radius: 4px;
}

.password-input__policy {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 0.75rem;
  margin-top: 0.4rem;
  font-size: 0.875rem;
  line-height: 1.35;
  color: rgb(var(--color-fg));
}

.password-input__count {
  flex-shrink: 0;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  color: rgb(var(--color-fg-muted));
}

.password-input__policy--met .password-input__count {
  color: #15803d;
}
</style>
