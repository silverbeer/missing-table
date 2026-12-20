<template>
  <div>
    <!-- Header -->
    <div class="mb-6">
      <h2 class="text-lg font-semibold text-fg">Quality of Play Rankings</h2>
      <p class="text-sm text-fg-muted mt-1">
        Homegrown · Updated weekly by MLS Next
      </p>
    </div>

    <!-- Filters -->
    <div class="mb-6 space-y-3">
      <!-- Division -->
      <div>
        <h3 class="text-sm font-medium text-fg mb-2">Division</h3>
        <div class="flex flex-wrap gap-2" role="group" aria-label="Division">
          <AppChip
            v-for="div in homegrownDivisions"
            :key="div.id"
            @click="selectedDivisionId = div.id"
            :selected="selectedDivisionId === div.id"
          >
            {{ div.name }}
          </AppChip>
        </div>
      </div>

      <!-- Age Group -->
      <div>
        <h3 class="text-sm font-medium text-fg mb-2">Age Group</h3>
        <div class="flex flex-wrap gap-2" role="group" aria-label="Age Group">
          <AppChip
            v-for="ag in qopAgeGroups"
            :key="ag.id"
            @click="selectedAgeGroupId = ag.id"
            :selected="selectedAgeGroupId === ag.id"
          >
            {{ ag.name }}
          </AppChip>
        </div>
      </div>
    </div>

    <!-- Loading -->
    <EmptyState v-if="loading" role="status">
      Loading QoP rankings...
    </EmptyState>

    <!-- Error -->
    <EmptyState v-else-if="error" role="alert">
      {{ error }}
    </EmptyState>

    <!-- No data -->
    <EmptyState v-else-if="!rankings.length">
      No QoP rankings available yet for this age group.
    </EmptyState>

    <!-- Rankings Table -->
    <div v-else class="overflow-x-auto">
      <div
        v-if="weekOf"
        class="flex items-center gap-2 text-xs text-fg-muted mb-2"
      >
        <AppButton
          v-if="prevSnapshotId != null"
          @click="goToSnapshot(prevSnapshotId)"
          :disabled="loading"
          :title="`Previous week${priorWeekOf ? ' (' + priorWeekOf + ')' : ''}`"
          aria-label="Previous snapshot"
        >
          ◀
        </AppButton>
        <span>
          Week of {{ weekOf
          }}<span v-if="priorWeekOf">
            &nbsp;·&nbsp; Prior week: {{ priorWeekOf }}</span
          >
        </span>
        <AppButton
          v-if="nextSnapshotId != null"
          @click="goToSnapshot(nextSnapshotId)"
          :disabled="loading"
          title="Next week"
          aria-label="Next snapshot"
        >
          ▶
        </AppButton>
      </div>

      <table class="min-w-full divide-y divide-line">
        <thead class="bg-brand-500">
          <tr>
            <th
              class="px-3 py-3 text-left text-xs font-semibold text-white/75 uppercase tracking-wider"
              title="Rank"
            >
              #
            </th>
            <th
              class="px-3 py-3 text-center text-xs font-semibold text-white/75 uppercase tracking-wider"
              title="Rank change from prior week"
            >
              +/-
            </th>
            <th
              class="px-4 py-3 text-left text-xs font-semibold text-white/75 uppercase tracking-wider"
            >
              Team
            </th>
            <th
              class="px-4 py-3 text-center text-xs font-semibold text-white/75 uppercase tracking-wider"
              title="Matches Played"
            >
              P
            </th>
            <th
              class="hidden sm:table-cell px-4 py-3 text-center text-xs font-semibold text-white/75 uppercase tracking-wider"
              title="Attacking Score"
            >
              ATT
            </th>
            <th
              class="hidden sm:table-cell px-4 py-3 text-center text-xs font-semibold text-white/75 uppercase tracking-wider"
              title="Defensive Score"
            >
              DEF
            </th>
            <th
              class="px-4 py-3 text-center text-xs font-semibold text-brand-200 uppercase tracking-wider"
              title="Quality of Play Score"
            >
              QoP
            </th>
          </tr>
        </thead>
        <tbody class="bg-card">
          <!-- Championship Qualification label before first row -->
          <tr v-if="rankings.length" class="border-0">
            <td colspan="7" class="px-0 py-0">
              <div class="flex items-center gap-2 pb-1 pt-1 px-3 bg-brand-50">
                <span
                  class="text-xs font-semibold text-brand-700 uppercase tracking-wide whitespace-nowrap"
                  >Championship Qualification</span
                >
              </div>
            </td>
          </tr>
          <template v-for="entry in rankings" :key="entry.rank">
            <tr
              class="hover:bg-surface-alt transition-colors border-b border-line"
            >
              <td class="px-3 py-3 text-sm text-fg-muted">
                {{ entry.rank }}
              </td>
              <td class="px-3 py-3 text-xs text-center">
                <RankChange :change="entry.rank_change" class="font-medium" />
              </td>
              <td class="px-4 py-3 text-sm font-medium text-fg">
                {{ entry.team_name }}
              </td>
              <td class="px-4 py-3 text-sm text-center text-fg-muted">
                {{ entry.matches_played ?? '—' }}
              </td>
              <td
                class="hidden sm:table-cell px-4 py-3 text-sm text-center text-fg-muted"
              >
                <QopScore
                  :score="entry.att_score"
                  :change="entry.att_change"
                  label="ATT"
                />
              </td>
              <td
                class="hidden sm:table-cell px-4 py-3 text-sm text-center text-fg-muted"
              >
                <QopScore
                  :score="entry.def_score"
                  :change="entry.def_change"
                  label="DEF"
                />
              </td>
              <td
                class="px-4 py-3 text-sm text-center font-bold text-brand-600 dark:text-brand-300"
              >
                <QopScore
                  :score="entry.qop_score"
                  :change="entry.qop_change"
                  label="QoP"
                />
              </td>
            </tr>
            <!-- Championship Qualification cutoff: after rank 5 -->
            <tr v-if="entry.rank === 5" class="border-0">
              <td colspan="7" class="px-0 py-0">
                <div
                  class="flex items-center gap-2 border-t-2 border-brand-500 pt-1 pb-1 px-3"
                >
                  <span
                    class="text-xs font-semibold text-brand-600 dark:text-brand-300 uppercase tracking-wide whitespace-nowrap"
                    >Premier Qualification</span
                  >
                </div>
              </td>
            </tr>
            <!-- Tournament cutoff: after rank 10 -->
            <tr v-if="entry.rank === 10" class="border-0">
              <td colspan="7" class="px-0 py-0">
                <div
                  class="flex items-center gap-2 border-t-2 border-danger/60 pt-1 pb-1 px-3"
                >
                  <span
                    class="text-xs font-semibold text-danger uppercase tracking-wide whitespace-nowrap"
                    >Not Invited — MLS NEXT Cup Tournament · Salt Lake City,
                    UT</span
                  >
                </div>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script>
import { ref, onMounted, watch } from 'vue';
import { useAuthStore } from '../stores/auth';
import { getApiBaseUrl } from '../config/api';
import QopScore from './table/QopScore.vue';
import RankChange from './table/RankChange.vue';
import AppButton from './ui/AppButton.vue';
import AppChip from './ui/AppChip.vue';
import EmptyState from './ui/EmptyState.vue';

export default {
  name: 'QoPStandings',
  components: { AppButton, AppChip, EmptyState, QopScore, RankChange },
  setup() {
    const authStore = useAuthStore();

    const homegrownDivisions = ref([]);
    const selectedDivisionId = ref(null);
    const qopAgeGroups = ref([]);
    const selectedAgeGroupId = ref(null);

    const rankings = ref([]);
    const weekOf = ref(null);
    const priorWeekOf = ref(null);
    const currentSnapshotId = ref(null);
    const prevSnapshotId = ref(null);
    const nextSnapshotId = ref(null);
    const loading = ref(false);
    const error = ref(null);

    const resolveIds = async () => {
      const [ageGroupsData, divisionsData, leaguesData] = await Promise.all([
        authStore.apiRequest(`${getApiBaseUrl()}/api/age-groups`),
        authStore.apiRequest(`${getApiBaseUrl()}/api/divisions`),
        authStore.apiRequest(`${getApiBaseUrl()}/api/leagues`),
      ]);

      const homegrown = leaguesData.find(l => l.name === 'Homegrown');
      if (!homegrown) {
        error.value = 'Homegrown league not found.';
        return false;
      }

      const divs = divisionsData
        .filter(d => Number(d.league_id) === Number(homegrown.id))
        .sort((a, b) => a.name.localeCompare(b.name));
      if (!divs.length) {
        error.value = 'No divisions found for Homegrown league.';
        return false;
      }
      homegrownDivisions.value = divs;

      const northeast = divs.find(d => d.name === 'Northeast');
      selectedDivisionId.value = northeast ? northeast.id : divs[0].id;

      const relevant = ageGroupsData
        .filter(ag => ag.name === 'U13' || ag.name === 'U14')
        .sort((a, b) => a.name.localeCompare(b.name));
      qopAgeGroups.value = relevant;

      const u14 = relevant.find(ag => ag.name === 'U14');
      selectedAgeGroupId.value = u14 ? u14.id : (relevant[0]?.id ?? null);

      return true;
    };

    const fetchRankings = async () => {
      if (!selectedAgeGroupId.value || !selectedDivisionId.value) return;

      loading.value = true;
      error.value = null;

      try {
        const params = new URLSearchParams({
          division_id: selectedDivisionId.value,
          age_group_id: selectedAgeGroupId.value,
        });
        if (currentSnapshotId.value != null) {
          params.set('snapshot_id', currentSnapshotId.value);
        }
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/qop-rankings?${params}`
        );
        rankings.value = data.rankings ?? [];
        weekOf.value = data.week_of ?? null;
        priorWeekOf.value = data.prior_week_of ?? null;
        currentSnapshotId.value = data.snapshot_id ?? null;
        prevSnapshotId.value = data.prev_snapshot_id ?? null;
        nextSnapshotId.value = data.next_snapshot_id ?? null;
      } catch (err) {
        error.value = err.message;
      } finally {
        loading.value = false;
      }
    };

    const goToSnapshot = id => {
      currentSnapshotId.value = id;
      fetchRankings();
    };

    // Changing filters should always return to the newest snapshot for the
    // new (division, age_group) pair — otherwise a stale snapshot_id from the
    // prior selection would 404 and render empty.
    watch([selectedAgeGroupId, selectedDivisionId], () => {
      currentSnapshotId.value = null;
      fetchRankings();
    });

    onMounted(async () => {
      const ok = await resolveIds();
      if (ok) await fetchRankings();
    });

    return {
      homegrownDivisions,
      selectedDivisionId,
      qopAgeGroups,
      selectedAgeGroupId,
      rankings,
      weekOf,
      priorWeekOf,
      prevSnapshotId,
      nextSnapshotId,
      loading,
      error,
      goToSnapshot,
    };
  },
};
</script>
