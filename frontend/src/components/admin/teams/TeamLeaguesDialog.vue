<template>
  <AppDialog
    :title="`Manage League Assignments - ${team.name}`"
    max-width="max-w-[600px]"
    data-testid="team-leagues"
    @close="$emit('close')"
  >
    <p class="text-sm text-fg-muted">
      Assign this team to age groups and divisions. Each assignment creates a
      league participation.
    </p>

    <section>
      <h4 class="mb-2 text-sm font-semibold">Current Assignments</h4>
      <ul
        v-if="team.team_mappings?.length"
        class="divide-y divide-line rounded-xl border border-line"
      >
        <li
          v-for="mapping in team.team_mappings"
          :key="`${mapping.age_groups.id}-${mapping.divisions.id}`"
          class="flex items-center justify-between gap-3 px-3 text-sm"
        >
          <span>
            <strong>{{
              mapping.divisions.leagues?.name || 'Unknown League'
            }}</strong>
            / {{ mapping.divisions.name }} / {{ mapping.age_groups.name }}
          </span>
          <AppButton variant="quiet" :disabled="busy" @click="remove(mapping)"
            >Remove</AppButton
          >
        </li>
      </ul>
      <p v-else class="text-sm italic text-fg-muted">
        No league assignments yet
      </p>
    </section>

    <form class="space-y-3 border-t border-line pt-4" @submit.prevent="add">
      <h4 class="text-sm font-semibold">Add New Assignment</h4>
      <div class="grid gap-3 sm:grid-cols-3">
        <AppField label="League" for="mapping-league">
          <AppSelect
            id="mapping-league"
            v-model="form.leagueId"
            class="w-full"
            required
          >
            <option value="">Select League</option>
            <option v-for="l in leagues" :key="l.id" :value="l.id">
              {{ l.name }}
            </option>
          </AppSelect>
        </AppField>
        <AppField label="Division" for="mapping-division">
          <AppSelect
            id="mapping-division"
            v-model="form.divisionId"
            class="w-full"
            required
            :disabled="!form.leagueId"
          >
            <option value="">
              {{ form.leagueId ? 'Select Division' : 'Select League first' }}
            </option>
            <option v-for="d in leagueDivisions" :key="d.id" :value="d.id">
              {{ d.name }}
            </option>
          </AppSelect>
        </AppField>
        <AppField label="Age Group" for="mapping-age">
          <AppSelect
            id="mapping-age"
            v-model="form.ageGroupId"
            class="w-full"
            required
          >
            <option value="">Select Age Group</option>
            <option v-for="a in ageGroups" :key="a.id" :value="a.id">
              {{ a.name }}
            </option>
          </AppSelect>
        </AppField>
      </div>
      <AppNotice v-if="error">{{ error }}</AppNotice>
      <AppButton variant="primary" type="submit" :disabled="busy">{{
        busy ? 'Saving…' : 'Add Assignment'
      }}</AppButton>
    </form>

    <template #footer>
      <AppButton @click="$emit('close')">Close</AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppField from '@/components/ui/AppField.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { ask } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';

/** Which divisions a team plays in, per age group (SB-2253). */
const props = defineProps({
  team: { type: Object, required: true },
  ageGroups: { type: Array, required: true },
  leagues: { type: Array, required: true },
  divisions: { type: Array, required: true },
  // Reads the team again after a change.
  reload: { type: Function, required: true },
});
defineEmits(['close']);

const authStore = useAuthStore();
const url = `${getApiBaseUrl()}/api/team-mappings`;
const blank = () => ({ leagueId: '', divisionId: '', ageGroupId: '' });
const form = ref(blank());
const busy = ref(false);
const error = ref('');

const leagueDivisions = computed(() =>
  props.divisions.filter(d => d.league_id === form.value.leagueId)
);
// A division of the league before would be sent without being seen.
watch(
  () => form.value.leagueId,
  () => (form.value.divisionId = '')
);

const change = async request => {
  busy.value = true;
  error.value = '';
  try {
    await request();
    await props.reload();
    return true;
  } catch (err) {
    error.value = err.message || 'Could not change the assignments.';
    return false;
  } finally {
    busy.value = false;
  }
};

const add = async () => {
  const added = await change(() =>
    authStore.apiRequest(url, {
      method: 'POST',
      body: JSON.stringify({
        team_id: props.team.id,
        age_group_id: form.value.ageGroupId,
        division_id: form.value.divisionId,
      }),
    })
  );
  if (added) form.value = blank();
};

const remove = async mapping => {
  const yes = await ask({
    title: 'Remove this league assignment?',
    message: `${props.team.name} will no longer play in ${mapping.divisions.name} at ${mapping.age_groups.name}.`,
    confirmText: 'Remove',
    danger: true,
  });
  if (!yes) return;
  await change(() =>
    authStore.apiRequest(
      `${url}/${props.team.id}/${mapping.age_groups.id}/${mapping.divisions.id}`,
      { method: 'DELETE' }
    )
  );
};
</script>
