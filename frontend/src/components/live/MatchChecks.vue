<template>
  <div v-if="failed" class="match-checks failed" data-testid="checks-failed">
    <span>Couldn't check for missing players.</span>
    <button type="button" @click="load">Retry</button>
  </div>
  <div
    v-else-if="warnings.length"
    class="match-checks"
    role="status"
    data-testid="match-checks"
  >
    <section v-for="team in byTeam" :key="team.id">
      <h4>{{ team.name }}</h4>
      <ul>
        <li
          v-for="w in team.warnings"
          :key="w.code"
          :data-testid="`check-${w.code}`"
        >
          {{ w.message }}
          <strong v-if="w.players.length">{{
            w.players.map(playerLabel).join(', ')
          }}</strong>
        </li>
      </ul>
      <button
        v-if="fixLabel"
        type="button"
        data-testid="checks-fix"
        @click="emit('fix', team.id)"
      >
        {{ fixLabel }}
      </button>
    </section>
  </div>
</template>

<script setup>
/**
 * Warnings about a live-scored match (SB-2204): a short lineup before
 * kick-off, players with no minutes at full time. The backend holds every
 * rule (match_checks.py) and knows which apply now; this only shows them.
 * Nothing to say renders nothing.
 */
import { computed, onMounted, ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';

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

// "#32 Declan M"; just "#32" for a player known only by number.
function playerLabel({ jersey_number: number, name }) {
  const tag = number != null ? `#${number}` : '';
  if (!name || name === tag || name === String(number)) return tag || 'Unnamed';
  return `${tag} ${name}`.trim();
}
</script>

<style scoped>
.match-checks {
  margin: 12px 0;
  padding: 10px 12px;
  border-left: 4px solid #ffc107;
  border-radius: 6px;
  /* Solid: the match page behind it may be light. */
  background: #3a3133;
  color: #ffe9a8;
  font-size: 14px;
  text-align: left;
}

.match-checks.failed {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

section + section {
  margin-top: 10px;
}

h4 {
  margin: 0 0 4px;
  color: white;
  font-weight: 600;
}

ul {
  margin: 0;
  padding-left: 18px;
  list-style: disc;
}

li + li {
  margin-top: 4px;
}

button {
  min-height: 40px;
  margin-top: 8px;
  padding: 6px 14px;
  border: 1px solid #ffc107;
  border-radius: 6px;
  background: transparent;
  color: #ffc107;
  font-weight: 600;
}

.failed button {
  margin-top: 0;
}
</style>
