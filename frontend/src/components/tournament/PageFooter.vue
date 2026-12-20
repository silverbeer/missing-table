<template>
  <!-- A large tournament's list: how much of it is on screen, and the next
       page. No count is shown until the server has given one. -->
  <div
    class="mt-2 mb-6 flex flex-wrap items-center justify-center gap-3 text-sm text-fg-muted"
    data-testid="tournament-page-footer"
  >
    <span v-if="total != null" data-testid="tournament-shown">
      Showing {{ shown }} of {{ total }}
      {{ total === 1 ? 'match' : 'matches' }}
    </span>
    <span v-if="error" data-testid="tournament-more-error">{{ error }}</span>
    <AppButton
      v-if="hasMore"
      :disabled="loading"
      data-testid="tournament-load-more"
      @click="$emit('load-more')"
      >{{ loading ? 'Loading…' : 'Load more' }}</AppButton
    >
  </div>
</template>

<script setup>
import AppButton from '../ui/AppButton.vue';

// SB-2271, from TournamentMatchCenter.
defineProps({
  shown: { type: Number, required: true },
  total: { type: Number, default: null },
  error: { type: String, default: null },
  hasMore: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
});
defineEmits(['load-more']);
</script>
