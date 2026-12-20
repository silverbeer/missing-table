<template>
  <AppDialog
    :title="`Manage Teams for ${player.display_name || 'Unknown'}`"
    max-width="max-w-[600px]"
    @close="$emit('close')"
  >
    <section>
      <h4 class="mb-2 text-sm font-semibold">Current Team Assignments</h4>
      <ul
        v-if="player.current_teams?.length"
        class="divide-y divide-line rounded-xl border border-line"
      >
        <li
          v-for="assignment in player.current_teams"
          :key="assignment.id"
          class="flex items-center justify-between gap-3 px-3 text-sm"
        >
          <span>
            <strong>{{ assignment.team?.name || 'Unknown' }}</strong>
            <span class="text-fg-muted">
              ({{ assignment.season?.name || 'Unknown Season' }})</span
            >
          </span>
          <AppButton variant="quiet" :disabled="busy" @click="end(assignment)"
            >End</AppButton
          >
        </li>
      </ul>
      <p v-else class="text-sm text-fg-muted">No current assignments</p>
    </section>

    <form class="space-y-4 border-t border-line pt-4" @submit.prevent="add">
      <h4 class="text-sm font-semibold">Add Team Assignment</h4>
      <TeamSeasonFields
        v-model="form"
        :teams="teams"
        :seasons="seasons"
        :age-groups="ageGroups"
        no-age="Auto (from team)"
        age-hint="Set explicitly for umbrella teams (e.g. IFA fields U13–U15) or to play a player up."
      />
      <AppCheck v-model="form.is_current">Current team</AppCheck>
      <AppNotice v-if="error">{{ error }}</AppNotice>
      <div>
        <AppButton variant="primary" type="submit" :disabled="busy">{{
          busy ? 'Saving…' : 'Add Team'
        }}</AppButton>
      </div>
    </form>

    <template #footer>
      <AppButton @click="$emit('close')">Close</AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import { ask } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import TeamSeasonFields from './TeamSeasonFields.vue';

/** The teams a player is in, per season (SB-2253). */
const props = defineProps({
  player: { type: Object, required: true },
  teams: { type: Array, required: true },
  seasons: { type: Array, required: true },
  ageGroups: { type: Array, required: true },
  // Reads the player again after a change.
  reload: { type: Function, required: true },
});
defineEmits(['close']);

const authStore = useAuthStore();
const url = `${getApiBaseUrl()}/api/admin/players`;
const blank = () => ({
  team_id: null,
  season_id: null,
  age_group_id: null,
  jersey_number: null,
  is_current: true,
});
const form = ref(blank());
const busy = ref(false);
const error = ref('');

const change = async request => {
  busy.value = true;
  error.value = '';
  try {
    await request();
    await props.reload();
    return true;
  } catch (err) {
    error.value = err.message || "Could not change the player's teams.";
    return false;
  } finally {
    busy.value = false;
  }
};

const add = async () => {
  const added = await change(() =>
    authStore.apiRequest(`${url}/${props.player.id}/teams`, {
      method: 'POST',
      body: JSON.stringify({
        ...form.value,
        jersey_number: form.value.jersey_number || null,
      }),
    })
  );
  if (added) form.value = blank();
};

const end = async assignment => {
  const yes = await ask({
    title: 'End this team assignment?',
    message: `${props.player.display_name || 'This player'} will no longer be in ${assignment.team?.name || 'the team'}.`,
    confirmText: 'End',
    danger: true,
  });
  if (!yes) return;
  await change(() =>
    authStore.apiRequest(`${url}/teams/${assignment.id}/end`, {
      method: 'PUT',
    })
  );
};
</script>
