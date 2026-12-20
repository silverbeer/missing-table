<template>
  <AdminPage
    testid="tournament-matches"
    loading-text="Loading matches…"
    :loading="loading"
    :error="error"
    @retry="load"
  >
    <!-- The detail response is one unpaged query, so a big tournament arrives
         cut short. Say so rather than let it pass for all of it (SB-1749). -->
    <AppNotice
      v-if="total > matches.length"
      tone="warning"
      class="mb-3"
      data-testid="admin-matches-truncated"
      >Showing the first {{ matches.length }} of {{ total }} matches.</AppNotice
    >
    <AdminTable v-if="matches.length" :columns="COLUMNS">
      <tr v-for="match in matches" :key="match.id">
        <td class="whitespace-nowrap">{{ calendarDay(match.match_date) }}</td>
        <td class="text-fg-muted">
          {{ ROUNDS[match.tournament_round] || match.tournament_round || '—' }}
          <span v-if="match.tournament_group" class="block text-xs">{{
            match.tournament_group
          }}</span>
        </td>
        <td class="min-w-[12rem]">
          <strong>{{ match.home_team?.name }}</strong> vs
          <strong>{{ match.away_team?.name }}</strong>
        </td>
        <td class="whitespace-nowrap">
          {{ resultText(match) || '—' }}
          <span
            v-if="match.home_penalty_score != null"
            class="block text-xs text-fg-muted"
            >{{ match.home_penalty_score }} -
            {{ match.away_penalty_score }} pens</span
          >
        </td>
        <td>
          <StatusBadge :tone="statusTone(match.match_status)">{{
            statusLabel(match.match_status)
          }}</StatusBadge>
        </td>
        <AdminRowActions @edit="open(match)" @delete="remove(match)" />
      </tr>
    </AdminTable>
    <p v-else class="text-sm text-fg-muted">No matches yet.</p>
    <AppButton class="mt-3" @click="open(null)">+ Add Match</AppButton>
  </AdminPage>

  <TournamentMatchDialog
    v-if="dialog"
    :tournament="tournament"
    :match="dialog.match"
    :teams="teams"
    :seasons="seasons"
    :age-groups="ageGroups"
    @saved="saved"
    @close="dialog = null"
  />
</template>

<script setup>
import { onMounted, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { ask, tell } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { calendarDay } from '@/utils/dates';
import { resultText, statusLabel, statusTone } from '@/utils/matchEdit';
import { ROUND_LABELS_LONG as ROUNDS } from '@/utils/tournamentRounds';
import AdminPage from '../AdminPage.vue';
import AdminRowActions from '../AdminRowActions.vue';
import AdminTable from '../AdminTable.vue';
import TournamentMatchDialog from './TournamentMatchDialog.vue';

/** One tournament's matches (SB-2264). Emits `count` once it is known. */
const props = defineProps({
  tournament: { type: Object, required: true },
  teams: { type: Array, required: true },
  seasons: { type: Array, required: true },
  ageGroups: { type: Array, required: true },
});
const emit = defineEmits(['count']);

const COLUMNS = [
  'Date',
  'Round',
  'Match',
  'Score',
  'Status',
  { label: 'Actions', hidden: true },
];

const authStore = useAuthStore();
const api = getApiBaseUrl();
const matches = ref([]);
const total = ref(0);
const loading = ref(true);
const error = ref(null);

const load = async () => {
  loading.value = !matches.value.length;
  error.value = null;
  const url = `${api}/api/tournaments/${props.tournament.id}`;
  try {
    // The exact total is asked for separately; without it the loaded rows are
    // all we know.
    const [detail, counted] = await Promise.all([
      authStore.apiRequest(url),
      authStore.apiRequest(`${url}/matches?limit=1`).catch(() => null),
    ]);
    matches.value = detail?.matches || [];
    total.value = Math.max(counted?.total ?? 0, matches.value.length);
    emit('count', total.value);
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
};

// { match } while the dialog is open; a new one has no match.
const dialog = ref(null);
const open = match => (dialog.value = { match });
const saved = () => {
  dialog.value = null;
  return load();
};

const remove = async match => {
  const yes = await ask({
    title: 'Delete match?',
    message: `${match.home_team?.name} vs ${match.away_team?.name} on ${calendarDay(match.match_date)} will be deleted.`,
    confirmText: 'Delete',
    danger: true,
  });
  if (!yes) return;
  try {
    await authStore.apiRequest(
      `${api}/api/admin/tournaments/${props.tournament.id}/matches/${match.id}`,
      { method: 'DELETE' }
    );
    await load();
  } catch (err) {
    tell(err.message || 'Could not delete the match.', 'danger');
  }
};

onMounted(load);
</script>
