<template>
  <AdminRecordDialog
    title="Edit Team"
    max-width="max-w-[600px]"
    save-label="Update"
    :saving="saving"
    :error="error"
    data-testid="team-modal"
    @save="save"
    @close="$emit('close')"
  >
    <TeamBasics v-model="form" :clubs="clubs" :own-club-id="ownClubId" />

    <div>
      <p class="mb-1 text-sm font-semibold">Current Age Groups</p>
      <div class="flex flex-wrap gap-1">
        <StatusBadge v-for="ageGroup in ageGroups" :key="ageGroup.id">{{
          ageGroup.name
        }}</StatusBadge>
        <em v-if="!ageGroups.length" class="text-sm text-fg-muted"
          >No age groups assigned</em
        >
      </div>
      <p class="mt-1 text-xs text-fg-muted">
        Use the "Leagues" button to manage age group assignments
      </p>
    </div>

    <div>
      <p class="mb-1 text-sm font-semibold">Match Type Participation</p>
      <p v-if="!ageGroups.length" class="text-xs text-fg-muted">
        Assign an age group first (via the "Leagues" button) to set match type
        participation.
      </p>
      <p v-else-if="loadFailed" class="text-sm text-fg-muted" role="alert">
        Couldn't load what this team plays in.
        <AppButton variant="quiet" @click="loadParticipation"
          >Try again</AppButton
        >
      </p>
      <p v-else-if="!plays" class="text-sm text-fg-muted" role="status">
        Loading…
      </p>
      <template v-else>
        <!-- Each box is one match type for one age group. -->
        <div class="overflow-x-auto rounded-lg border border-line">
          <table class="min-w-full text-sm">
            <thead class="bg-surface-alt text-xs text-fg-muted">
              <tr>
                <th scope="col" class="px-2.5 py-2 text-left">Age Group</th>
                <th
                  v-for="type in matchTypes"
                  :key="type.id"
                  scope="col"
                  class="px-2.5 py-2 text-center"
                >
                  {{ type.name }}
                </th>
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr
                v-for="ageGroup in ageGroups"
                :key="ageGroup.id"
                data-participation-row
              >
                <th scope="row" class="px-2.5 text-left font-semibold">
                  {{ ageGroup.name }}
                </th>
                <td
                  v-for="type in matchTypes"
                  :key="type.id"
                  class="px-2.5 text-center"
                >
                  <AppCheck
                    :model-value="plays.has(cell(type.id, ageGroup.id))"
                    :data-participation-cell="cell(type.id, ageGroup.id)"
                    @update:model-value="toggle(cell(type.id, ageGroup.id))"
                  >
                    <span class="sr-only"
                      >{{ ageGroup.name }} plays {{ type.name }}</span
                    >
                  </AppCheck>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="mt-1 text-xs text-fg-muted">
          Enable each match type per age group. Changes apply on Update.
        </p>
      </template>
    </div>

    <AppCheck v-model="form.academyTeam">Pro Academy Team</AppCheck>

    <template #after>
      <InstagramTagsEditor kind="teams" :entity-id="team.id" />
    </template>
  </AdminRecordDialog>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import {
  cell,
  cellIds,
  participationChanges,
  participationOf,
} from '@/utils/adminTeams';
import AdminRecordDialog from '../AdminRecordDialog.vue';
import InstagramTagsEditor from '../InstagramTagsEditor.vue';
import TeamBasics from './TeamBasics.vue';

/** Change a team, and what it plays in per age group (SB-362, SB-2253). */
const props = defineProps({
  team: { type: Object, required: true },
  clubs: { type: Array, required: true },
  ownClubId: { type: Number, default: null },
  matchTypes: { type: Array, required: true },
});
const emit = defineEmits(['saved', 'close']);

const authStore = useAuthStore();
const url = `${getApiBaseUrl()}/api/teams/${props.team.id}`;
const form = ref({
  name: props.team.name,
  city: props.team.city,
  clubId: props.team.club_id || null,
  academyTeam: props.team.academy_team || false,
});
const ageGroups = computed(() => (props.team.age_groups || []).filter(Boolean));

// What the server has, and what is ticked. `plays` is null until loaded.
let saved = new Set();
const plays = ref(null);
const loadFailed = ref(false);
const loadParticipation = async () => {
  loadFailed.value = false;
  try {
    saved = participationOf(await authStore.apiRequest(`${url}/match-types`));
    plays.value = new Set(saved);
  } catch {
    loadFailed.value = true;
  }
};
const toggle = key => {
  const next = new Set(plays.value);
  if (!next.delete(key)) next.add(key);
  plays.value = next;
};

/** Sends each changed box by itself. Returns how many did not go through. */
const saveParticipation = async () => {
  const { added, removed } = participationChanges(saved, plays.value || saved);
  let failed = 0;
  for (const key of [...added, ...removed]) {
    const [matchTypeId, ageGroupId] = cellIds(key);
    const adding = added.includes(key);
    try {
      await (adding
        ? authStore.apiRequest(`${url}/match-types`, {
            method: 'POST',
            body: JSON.stringify({
              match_type_id: matchTypeId,
              age_group_id: ageGroupId,
            }),
          })
        : authStore.apiRequest(
            `${url}/match-types/${matchTypeId}/${ageGroupId}`,
            { method: 'DELETE' }
          ));
      if (adding) saved.add(key);
      else saved.delete(key);
    } catch (err) {
      console.error(`Could not change match type ${key}:`, err);
      failed += 1;
    }
  }
  return failed;
};

const saving = ref(false);
const error = ref('');
const save = async () => {
  saving.value = true;
  error.value = '';
  try {
    await authStore.apiRequest(url, {
      method: 'PUT',
      body: JSON.stringify({
        name: form.value.name,
        city: form.value.city,
        club_id: form.value.clubId,
        academy_team: form.value.academyTeam,
      }),
    });
    if (await saveParticipation())
      error.value =
        'Team saved, but some match-type changes failed to apply. Please try again.';
    else emit('saved');
  } catch (err) {
    error.value = err.message || 'Could not update the team.';
  } finally {
    saving.value = false;
  }
};

onMounted(loadParticipation);
</script>
