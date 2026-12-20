<template>
  <AdminPage
    title="Tournaments"
    testid="admin-tournaments"
    :loading="loading"
    :error="error"
    :empty="!tournaments.length"
    empty-title="No tournaments yet"
    empty-text='Choose "Add Tournament" to create one.'
    @retry="load"
  >
    <template #actions>
      <AppButton variant="primary" @click="dialog = { tournament: null }"
        >Add Tournament</AppButton
      >
    </template>

    <ul class="space-y-3">
      <li
        v-for="t in tournaments"
        :key="t.id"
        class="rounded-xl border border-line bg-card"
        :data-testid="`tournament-${t.id}`"
      >
        <div class="flex flex-wrap items-center gap-x-4 gap-y-1 p-3 sm:px-4">
          <button
            type="button"
            class="min-w-0 flex-1 basis-64 cursor-pointer text-left"
            :aria-expanded="openId === t.id"
            data-testid="tournament-toggle"
            @click="openId = openId === t.id ? null : t.id"
          >
            <span class="flex flex-wrap items-center gap-1.5">
              <span aria-hidden="true" class="text-xs text-fg-muted">{{
                openId === t.id ? '▼' : '▶'
              }}</span>
              <strong>{{ t.name }}</strong>
              <StatusBadge>ID {{ t.id }}</StatusBadge>
              <StatusBadge v-if="!t.is_active" tone="warning"
                >Inactive</StatusBadge
              >
              <StatusBadge
                v-for="ag in t.age_groups || []"
                :key="ag.id"
                tone="info"
                >{{ ag.name }}</StatusBadge
              >
            </span>
            <span class="mt-0.5 block text-sm text-fg-muted">
              {{ calendarDay(t.start_date) }}
              <template v-if="t.end_date">
                – {{ calendarDay(t.end_date) }}</template
              >
              <template v-if="t.location"> · {{ t.location }}</template>
            </span>
          </button>
          <!-- A count that could not be loaded is absent, never 0. -->
          <span
            class="text-sm text-fg-muted"
            :title="
              typeof t.match_count === 'number'
                ? undefined
                : 'Match count unavailable'
            "
            >{{ t.match_count ?? '—' }}
            {{ t.match_count === 1 ? 'match' : 'matches' }}</span
          >
          <span class="-my-2 flex">
            <AppButton variant="quiet" @click="dialog = { tournament: t }"
              >Edit</AppButton
            >
            <AppButton variant="quiet" @click="remove(t)">Delete</AppButton>
          </span>
        </div>
        <div v-if="openId === t.id" class="border-t border-line p-3 sm:p-4">
          <TournamentMatches
            :tournament="t"
            :teams="sortedTeams"
            :seasons="seasons || []"
            :age-groups="ageGroups || []"
            @count="t.match_count = $event"
          />
        </div>
      </li>
    </ul>
  </AdminPage>

  <TournamentDialog
    v-if="dialog"
    :tournament="dialog.tournament"
    :seasons="seasons || []"
    :age-groups="ageGroups || []"
    @saved="saved"
    @close="dialog = null"
  />
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { ask, tell } from '@/composables/useMessages';
import { useReferenceList } from '@/composables/useReferenceList';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { calendarDay } from '@/utils/dates';
import AdminPage from './AdminPage.vue';
import TournamentDialog from './tournaments/TournamentDialog.vue';
import TournamentMatches from './tournaments/TournamentMatches.vue';

const authStore = useAuthStore();
const url = `${getApiBaseUrl()}/api/admin/tournaments`;
const tournaments = ref([]);
const loading = ref(true);
const error = ref(null);
// The tournament whose matches are on screen.
const openId = ref(null);
// { tournament } while the dialog is open; a new one has no tournament.
const dialog = ref(null);

// Every team, including the ones with no league, made for a tournament
// (SB-817, SB-819).
const { list: teams, load: loadTeams } = useReferenceList(
  'teams?for_match_edit=true'
);
const { list: seasons, load: loadSeasons } = useReferenceList('seasons');
const { list: ageGroups, load: loadAgeGroups } = useReferenceList('age-groups');
const sortedTeams = computed(() =>
  [...(teams.value || [])].sort((a, b) =>
    (a.name || '').localeCompare(b.name || '')
  )
);

const load = async () => {
  loading.value = !tournaments.value.length;
  error.value = null;
  try {
    tournaments.value = (await authStore.apiRequest(url)) || [];
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
};
const saved = () => {
  dialog.value = null;
  return load();
};

const remove = async tournament => {
  const yes = await ask({
    title: 'Delete tournament?',
    message: `"${tournament.name}" will be deleted. Its matches are unlinked, not deleted.`,
    confirmText: 'Delete',
    danger: true,
  });
  if (!yes) return;
  try {
    await authStore.apiRequest(`${url}/${tournament.id}`, { method: 'DELETE' });
    if (openId.value === tournament.id) openId.value = null;
    await load();
  } catch (err) {
    tell(err.message || 'Could not delete the tournament.', 'danger');
  }
};

onMounted(() =>
  Promise.all([load(), loadTeams(), loadSeasons(), loadAgeGroups()])
);
</script>
