<template>
  <AppNotice v-if="failed" tone="warning" data-testid="checks-failed">
    <div class="flex items-center justify-between gap-2">
      Couldn't check for missing players.
      <AppButton @click="load">Retry</AppButton>
    </div>
  </AppNotice>
  <AppNotice
    v-else-if="warnings.length"
    tone="warning"
    data-testid="match-checks"
  >
    <div class="space-y-3">
      <section v-for="team in byTeam" :key="team.id">
        <h4 class="mb-1 font-semibold">{{ team.name }}</h4>
        <ul class="list-disc space-y-1 pl-5">
          <li
            v-for="w in team.warnings"
            :key="w.code"
            :data-testid="`check-${w.code}`"
          >
            {{ w.message }}
            <strong v-if="w.players.length">{{
              w.players.map(p => playerLabel(p) || 'Unnamed').join(', ')
            }}</strong>
          </li>
        </ul>
        <AppButton
          v-if="fixLabel"
          class="mt-2"
          data-testid="checks-fix"
          @click="emit('fix', team.id)"
          >{{ fixLabel }}</AppButton
        >
      </section>
    </div>
  </AppNotice>
</template>

<script setup>
/**
 * Warnings about a live-scored match (SB-2204): a short lineup before
 * kick-off, players with no minutes at full time. The backend holds every
 * rule (match_checks.py) and knows which apply now; this only shows them.
 * Nothing to say renders nothing.
 */
import { computed, onMounted, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { playerLabel } from '@/utils/playerLabel';

const props = defineProps({
  matchId: { type: [Number, String], required: true },
  // Text of the button that takes the scorer to where it is put right.
  fixLabel: { type: String, default: '' },
});
// loaded: the warnings found; fix: the team id to correct.
const emit = defineEmits(['loaded', 'fix']);

const authStore = useAuthStore();
const warnings = ref([]);
const failed = ref(false);

async function load() {
  failed.value = false;
  try {
    const result = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/matches/${props.matchId}/checks`
    );
    warnings.value = result?.warnings || [];
    emit('loaded', warnings.value);
  } catch (err) {
    console.error('Error checking match:', err);
    failed.value = true;
  }
}
onMounted(load);
defineExpose({ load });

const byTeam = computed(() => {
  const teams = new Map();
  for (const w of warnings.value) {
    if (!teams.has(w.team_id)) {
      teams.set(w.team_id, { id: w.team_id, name: w.team_name, warnings: [] });
    }
    teams.get(w.team_id).warnings.push(w);
  }
  return [...teams.values()];
});
</script>
