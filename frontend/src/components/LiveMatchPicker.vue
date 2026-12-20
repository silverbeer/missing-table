<template>
  <!-- More than one match live and none chosen (SB-2272, from App.vue). -->
  <div class="p-4">
    <h2 class="text-xl font-bold mb-4">Live Matches</h2>
    <div class="space-y-3">
      <button
        v-for="match in matches"
        :key="match.match_id"
        @click="$emit('select', match.match_id)"
        class="w-full rounded-lg border border-line bg-surface-alt p-4 text-left hover:bg-line"
      >
        <div class="flex justify-between items-center">
          <div>
            <span class="font-semibold">{{ match.home_team_name }}</span>
            <span class="mx-2 text-fg-muted">vs</span>
            <span class="font-semibold">{{ match.away_team_name }}</span>
          </div>
          <div class="text-lg font-bold">
            {{ match.home_score ?? 0 }} - {{ match.away_score ?? 0 }}
          </div>
        </div>
      </button>
    </div>
  </div>
</template>

<script setup>
defineProps({
  matches: { type: Array, required: true },
});
defineEmits(['select']);
</script>
