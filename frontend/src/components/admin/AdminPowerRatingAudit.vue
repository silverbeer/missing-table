<template>
  <!--
    Power Rating audit (SB-1812) over GET /api/admin/power-rating/audit: the
    teams whose Elo and Massey places, within their island, differ by more
    than the gap. Investigate, never auto-fix. Admin only.
  -->
  <AdminPage
    title="Power Rating audit"
    testid="pr-audit"
    :loading="loading"
    loading-text="Loading audit..."
    :error="error || null"
    :empty="!result"
    @retry="fetchAudit"
  >
    <template #actions>
      <AppButton
        variant="primary"
        :disabled="recomputing"
        data-testid="pr-audit-recompute"
        @click="recomputeNow"
      >
        {{ recomputing ? 'Recomputing...' : 'Recompute now' }}
      </AppButton>
    </template>

    <template #top>
      <div class="mb-4 flex flex-wrap items-end gap-x-6 gap-y-4">
        <div>
          <p class="mb-1 text-sm font-semibold text-fg">Age Groups</p>
          <div
            role="group"
            aria-label="Age Groups"
            class="flex flex-wrap gap-2"
          >
            <AppChip
              v-for="age in AGE_GROUPS"
              :key="age"
              :selected="selectedAgeGroup === age"
              :data-testid="`pr-audit-age-${age}`"
              @click="selectedAgeGroup = age"
              >{{ age }}</AppChip
            >
          </div>
        </div>
        <AppField label="Flag gaps above (places)" for="pr-audit-min-gap">
          <div class="w-24">
            <AppInput
              id="pr-audit-min-gap"
              v-model="minGapInput"
              type="number"
              min="0"
              step="1"
              data-testid="pr-audit-min-gap"
              @change="applyMinGap"
            />
          </div>
        </AppField>
      </div>

      <!-- What the last "Recompute now" did, per age group -->
      <AppNotice
        v-if="recomputeError"
        class="mb-4"
        data-testid="pr-audit-recompute-error"
        >{{ recomputeError }}</AppNotice
      >
      <AppNotice
        v-if="recomputeSummary"
        tone="info"
        class="mb-4"
        data-testid="pr-audit-recompute-summary"
      >
        <p class="mb-1 font-semibold text-fg">
          Recomputed {{ recomputeSummary.league }}
        </p>
        <ul class="space-y-0.5">
          <li
            v-for="ag in recomputeSummary.age_groups"
            :key="ag.age_group"
            :data-testid="`pr-audit-recompute-${ag.age_group}`"
          >
            {{ recomputeLine(ag) }}
          </li>
        </ul>
      </AppNotice>
    </template>

    <div class="mb-4 space-y-1 text-xs text-fg-muted">
      <p
        v-if="summaryLine"
        class="text-sm font-semibold text-fg"
        data-testid="pr-audit-summary"
      >
        {{ summaryLine }}
      </p>
      <p data-testid="pr-audit-scope">{{ result.scope }}</p>
      <p data-testid="pr-audit-note">{{ result.note }}</p>
    </div>

    <!-- No run, or nothing to compare: the API's reason -->
    <EmptyState v-if="result.reason" data-testid="pr-audit-empty">{{
      result.reason
    }}</EmptyState>
    <EmptyState v-else-if="!rows.length" data-testid="pr-audit-none-flagged"
      >No gaps above {{ result.min_gap }} places.</EmptyState
    >

    <template v-else>
      <div class="hidden sm:block" data-testid="pr-audit-table">
        <AdminTable :columns="COLUMNS">
          <tr
            v-for="row in rows"
            :key="row.team_id"
            class="tabular-nums"
            data-testid="pr-audit-row"
          >
            <td class="font-semibold">{{ row.team }}</td>
            <td class="text-fg-muted">{{ row.conference || '—' }}</td>
            <td class="text-right">{{ formatRating(row.elo_rating) }}</td>
            <td class="text-right">{{ row.elo_rank }}</td>
            <td class="text-right">{{ row.massey_rank }}</td>
            <td class="text-right font-semibold">{{ formatGap(row.gap) }}</td>
            <td class="text-right">{{ row.mp }}</td>
            <td class="text-right">{{ row.xconf_mp }}</td>
            <td class="text-fg-muted">{{ badgeText(row.badges) }}</td>
          </tr>
        </AdminTable>
      </div>

      <ul
        class="divide-y divide-line rounded-xl border border-line sm:hidden"
        data-testid="pr-audit-list"
      >
        <li
          v-for="row in rows"
          :key="row.team_id"
          class="p-3 text-xs text-fg-muted"
          data-testid="pr-audit-item"
        >
          <p class="flex justify-between gap-2 text-sm font-semibold text-fg">
            <span>{{ row.team }}</span>
            <span>{{ formatGap(row.gap) }}</span>
          </p>
          <p>
            {{ row.conference || '—' }} · Elo {{ formatRating(row.elo_rating) }}
          </p>
          <p>
            Elo {{ row.elo_rank }} · Massey {{ row.massey_rank }} ·
            {{ row.mp }} MP · {{ row.xconf_mp }} cross-conf.
          </p>
          <p v-if="row.badges.length">{{ badgeText(row.badges) }}</p>
        </li>
      </ul>
    </template>
  </AdminPage>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { BADGES, formatRating, formatUpdated } from '@/utils/powerRating';
import AdminPage from './AdminPage.vue';
import AdminTable from './AdminTable.vue';

// The Power Rating covers Homegrown U15 to U19 (power-rating.md "Scope").
const AGE_GROUPS = ['U15', 'U16', 'U17', 'U19'];
const LEAGUE = 'Homegrown';
// About the worst 5% at the 2026-11-26 freeze (power-rating.md).
const DEFAULT_MIN_GAP = 30;
const MINUS = '−';
const right = label => ({ label, attrs: { class: 'px-2.5 py-3 text-right' } });
const COLUMNS = [
  'Team',
  'Conference',
  right('Elo'),
  right('Elo rank'),
  right('Massey rank'),
  right('Gap'),
  right('MP'),
  right('X-conf MP'),
  'Badges',
];

const authStore = useAuthStore();

const selectedAgeGroup = ref('U15');
const minGap = ref(DEFAULT_MIN_GAP);
const minGapInput = ref(DEFAULT_MIN_GAP);

const result = ref(null);
const loading = ref(false);
const error = ref('');

const recomputing = ref(false);
const recomputeSummary = ref(null);
const recomputeError = ref('');

const rows = computed(() => result.value?.teams || []);

const summaryLine = computed(() => {
  const r = result.value;
  if (!r?.run) return '';
  const parts = [`Run #${r.run.id}`];
  const updated = formatUpdated(r.run.computed_at);
  if (updated) parts.push(`updated ${updated}`);
  parts.push(`${r.teams_compared} teams compared`);
  parts.push(`${r.flagged_count} flagged above ${r.min_gap} places`);
  if (r.rank_correlation != null) {
    parts.push(`rank correlation ${r.rank_correlation.toFixed(2)}`);
  }
  return parts.join(' · ');
});

// Positive gap: Elo ranks the team higher than Massey does.
const formatGap = gap => {
  if (gap > 0) return `+${gap} Elo higher`;
  if (gap < 0) return `${MINUS}${Math.abs(gap)} Massey higher`;
  return '0';
};

const badgeText = badges =>
  (badges || []).map(b => BADGES[b]?.label || b).join(', ') || '—';

const recomputeLine = ag => {
  const parts = [`${ag.age_group}: ${ag.status}`];
  if (ag.run_id != null) parts.push(`run #${ag.run_id}`);
  if (ag.teams != null) parts.push(`${ag.teams} teams`);
  if (ag.reason) parts.push(ag.reason);
  return parts.join(' · ');
};

// A filter change mid-flight must not let the older answer land last.
let requestId = 0;

const fetchAudit = async () => {
  const id = ++requestId;
  loading.value = true;
  error.value = '';
  const params = new URLSearchParams({
    league: LEAGUE,
    age_group: selectedAgeGroup.value,
    min_gap: String(minGap.value),
  });
  try {
    const data = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/admin/power-rating/audit?${params}`
    );
    if (id !== requestId) return;
    result.value = data;
  } catch (err) {
    if (id !== requestId) return;
    result.value = null;
    error.value =
      err?.message || 'The Power Rating audit is unavailable right now.';
  } finally {
    if (id === requestId) loading.value = false;
  }
};

const applyMinGap = () => {
  const value = Number(minGapInput.value);
  if (!Number.isInteger(value) || value < 0) {
    minGapInput.value = minGap.value;
    return;
  }
  minGap.value = value;
};

const recomputeNow = async () => {
  recomputing.value = true;
  recomputeError.value = '';
  try {
    recomputeSummary.value = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/admin/power-rating/recompute?league=${LEAGUE}`,
      { method: 'POST' }
    );
    await fetchAudit();
  } catch (err) {
    recomputeSummary.value = null;
    recomputeError.value =
      err?.message || 'Could not recompute the power rating.';
  } finally {
    recomputing.value = false;
  }
};

watch([selectedAgeGroup, minGap], fetchAudit);
onMounted(fetchAudit);
</script>
