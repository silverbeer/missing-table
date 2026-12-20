<template>
  <div>
    <div class="relative">
      <AppInput
        :id="id"
        :model-value="modelValue"
        class="pr-17"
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
        @update:model-value="$emit('update:modelValue', $event)"
      />
      <!--
        Show/hide (SB-2080). On a phone a mistyped 8+ character password is
        the commonest way to fail a signup and not know why.
      -->
      <button
        type="button"
        class="absolute inset-y-0 right-1 min-w-[44px] rounded-md px-2.5 text-sm font-semibold text-fg-muted hover:text-fg focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-brand-400"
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
      class="mt-1.5 flex items-baseline justify-between gap-3 text-sm text-fg"
      data-testid="password-hint"
    >
      <span>{{ LENGTH_HINT }}</span>
      <span
        :class="[
          'shrink-0 font-semibold tabular-nums',
          lengthMet ? 'text-success' : 'text-fg-muted',
        ]"
        data-testid="password-count"
      >
        {{ lengthMet ? '✓' : `${length} / ${MIN_PASSWORD_LENGTH}` }}
      </span>
    </div>
  </div>
</template>

<script>
import { ref, computed } from 'vue';
import { MIN_PASSWORD_LENGTH, LENGTH_HINT } from '@/constants/password';
import AppInput from '@/components/ui/AppInput.vue';

export default {
  name: 'PasswordInput',
  components: { AppInput },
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
