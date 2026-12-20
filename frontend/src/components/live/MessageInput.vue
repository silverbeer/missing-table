<template>
  <div
    class="fixed inset-x-0 bottom-0 z-sticky border-t border-line bg-card px-4 py-3"
  >
    <div class="mx-auto max-w-[640px] space-y-2 lg:max-w-[800px]">
      <AppNotice v-if="error" data-testid="chat-send-error">{{
        error
      }}</AppNotice>
      <form class="flex gap-2" @submit.prevent="sendMessage">
        <AppInput
          v-model="message"
          class="flex-1"
          placeholder="Type a message..."
          aria-label="Message"
          maxlength="500"
          autocomplete="off"
          :disabled="disabled"
          data-testid="chat-input"
        />
        <AppButton
          type="submit"
          variant="primary"
          aria-label="Send"
          :disabled="disabled || !message.trim()"
          data-testid="chat-send"
          ><span aria-hidden="true">&#10148;</span></AppButton
        >
      </form>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';

const props = defineProps({
  disabled: { type: Boolean, default: false },
  // Why the last post failed, in words for the composer (SB-1324).
  error: { type: String, default: '' },
});
const emit = defineEmits(['send']);

const message = ref('');

// The draft stays until the parent confirms the post, so a refused message
// (or one held for the chat rules prompt) is not lost.
const sendMessage = () => {
  if (message.value.trim() && !props.disabled) {
    emit('send', message.value.trim());
  }
};
const clear = () => (message.value = '');

defineExpose({ clear });
</script>
