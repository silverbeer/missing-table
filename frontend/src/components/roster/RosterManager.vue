<template>
  <AppDialog
    :title="`Squad: ${teamName}`"
    max-width="max-w-[960px]"
    data-testid="roster-manager"
    @close="$emit('close')"
  >
    <div class="flex flex-wrap items-center gap-3">
      <AppSelect
        v-model="season"
        aria-label="Season"
        data-testid="roster-season-select"
      >
        <option v-for="s in seasons || []" :key="s.id" :value="s.id">
          {{ s.name }}
        </option>
      </AppSelect>
      <AppSelect
        v-model="ageFilter"
        aria-label="Age group"
        data-testid="roster-age-group-filter"
      >
        <option value="">All age groups</option>
        <option v-for="ag in filterAges" :key="ag.id" :value="ag.id">
          {{ ag.name }}
        </option>
        <option value="none">Unassigned</option>
      </AppSelect>
      <span class="ml-auto flex gap-2">
        <AppButton
          data-testid="bulk-import-button"
          @click="dialog = { kind: 'import' }"
          >Bulk Import</AppButton
        >
        <AppButton
          variant="primary"
          data-testid="add-player-button"
          @click="dialog = { kind: 'player' }"
          >+ Add Player</AppButton
        >
      </span>
    </div>

    <EmptyState v-if="loading" role="status">Loading squad…</EmptyState>
    <AppNotice v-else-if="error" data-testid="roster-error">
      {{ error }}
      <AppButton variant="quiet" @click="load">Try again</AppButton>
    </AppNotice>
    <EmptyState
      v-else-if="!visible.length"
      :title="
        squad.length
          ? 'No players in this age group'
          : 'No players in the squad yet'
      "
      data-testid="roster-empty"
      >Add players individually or use bulk import</EmptyState
    >
    <template v-else>
      <div class="flex min-h-[44px] flex-wrap items-center gap-x-4 gap-y-2">
        <AppCheck
          :model-value="picked.length === visible.length"
          data-testid="select-all-checkbox"
          @update:model-value="toggleAll"
          >Select all</AppCheck
        >
        <span class="text-sm text-fg-muted"
          >{{ visible.length }} player{{ visible.length === 1 ? '' : 's' }}
          <template v-if="picked.length"
            >· {{ picked.length }} selected</template
          ></span
        >
        <!-- One age group for everyone ticked (SB-69). -->
        <span
          v-if="picked.length"
          class="flex flex-wrap items-center gap-2"
          data-testid="bulk-age-group-bar"
        >
          <AppSelect
            v-model="bulkAge"
            aria-label="Age group for the selected players"
            data-testid="bulk-age-group-select"
          >
            <option :value="null" disabled>Age group…</option>
            <option v-for="ag in ageGroups || []" :key="ag.id" :value="ag.id">
              {{ ag.name }}
            </option>
          </AppSelect>
          <AppButton
            :disabled="!bulkAge || busy"
            data-testid="assign-age-group-button"
            @click="assign(picked, bulkAge)"
            >{{ busy ? 'Assigning…' : 'Assign Age Group' }}</AppButton
          >
        </span>
      </div>

      <AdminTable :key="tableKey" :columns="COLUMNS">
        <tr
          v-for="player in visible"
          :key="player.id"
          :data-testid="`roster-row-${player.id}`"
        >
          <td>
            <span class="-my-3 flex"
              ><AppCheck
                v-model="ticked"
                :value="player.id"
                :aria-label="`Select #${player.jersey_number}`"
                :data-testid="`select-player-${player.id}`"
            /></span>
          </td>
          <td class="font-bold tabular-nums">{{ player.jersey_number }}</td>
          <td class="min-w-[8rem]">{{ player.display_name }}</td>
          <td>
            <span class="-my-3 block"
              ><AppSelect
                :model-value="player.age_group_id ?? ''"
                :disabled="busy"
                :aria-label="`Age group of #${player.jersey_number}`"
                :data-testid="`row-age-group-${player.id}`"
                @update:model-value="assign([player.id], $event)"
              >
                <option value="" disabled>Not set</option>
                <option
                  v-for="ag in ageGroups || []"
                  :key="ag.id"
                  :value="ag.id"
                >
                  {{ ag.name }}
                </option>
              </AppSelect></span
            >
          </td>
          <td>
            <StatusBadge v-if="player.has_account" tone="success"
              >Linked</StatusBadge
            >
            <span v-else class="text-fg-muted">—</span>
          </td>
          <td class="text-fg-muted">
            {{ (player.positions || []).join(' ') || '—' }}
          </td>
          <td>
            <span class="-my-3 -mr-2 flex justify-end whitespace-nowrap">
              <AppButton
                variant="quiet"
                data-testid="edit-player-button"
                @click="dialog = { kind: 'player', player }"
                >Edit</AppButton
              >
              <AppButton
                variant="quiet"
                aria-label="Change shirt number"
                data-testid="change-number-button"
                @click="dialog = { kind: 'number', player }"
                >Number</AppButton
              >
              <AppButton
                v-if="!player.has_account"
                variant="quiet"
                data-testid="send-invite-button"
                @click="invite(player)"
                >Invite</AppButton
              >
              <AppButton
                variant="quiet"
                data-testid="delete-player-button"
                @click="remove(player)"
                >Remove</AppButton
              >
            </span>
          </td>
        </tr>
      </AdminTable>
    </template>
  </AppDialog>

  <SquadPlayerDialog
    v-if="dialog?.kind === 'player'"
    :team-id="teamId"
    :player="dialog.player"
    :season-id="season"
    :age-group-id="chosenAge"
    :age-groups="ageGroups || []"
    @saved="saved"
    @close="dialog = null"
  />
  <ShirtNumberDialog
    v-else-if="dialog?.kind === 'number'"
    :team-id="teamId"
    :player="dialog.player"
    @saved="saved"
    @close="dialog = null"
  />
  <SquadImportDialog
    v-else-if="dialog?.kind === 'import'"
    :team-id="teamId"
    :season-id="season"
    :age-group-id="chosenAge"
    :age-groups="ageGroups || []"
    @saved="imported"
    @close="dialog = null"
  />
  <AppDialog
    v-else-if="dialog?.kind === 'invite'"
    :title="`Invite for #${dialog.player.jersey_number}`"
    data-testid="invite-created-modal"
    @close="dialog = null"
  >
    <InviteCreated
      :invite="dialog.invite"
      :teams="[{ id: teamId, name: teamName }]"
      :age-groups="ageGroups || []"
    />
  </AppDialog>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import AdminTable from '@/components/admin/AdminTable.vue';
import InviteCreated from '@/components/admin/invites/InviteCreated.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { ask, tell } from '@/composables/useMessages';
import { useReferenceList } from '@/composables/useReferenceList';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import ShirtNumberDialog from './ShirtNumberDialog.vue';
import SquadImportDialog from './SquadImportDialog.vue';
import SquadPlayerDialog from './SquadPlayerDialog.vue';

/**
 * A team's squad for a season (SB-2254): who is in it, their age group, and
 * the invitation to claim their place.
 */
const props = defineProps({
  teamId: { type: Number, required: true },
  teamName: { type: String, required: true },
  // The season to open on.
  seasonId: { type: Number, required: true },
  // The age groups this team fields. The filter offers these, or all of them
  // when none are known.
  teamAgeGroups: { type: Array, default: () => [] },
});
defineEmits(['close']);

const COLUMNS = [
  { label: 'Select', hidden: true },
  '#',
  'Name',
  'Age Group',
  'Account',
  'Positions',
  { label: 'Actions', hidden: true },
];

const authStore = useAuthStore();
const url = `${getApiBaseUrl()}/api/teams/${props.teamId}`;
const { list: seasons, load: loadSeasons } = useReferenceList('seasons');
const { list: ageGroups, load: loadAgeGroups } = useReferenceList('age-groups');

const squad = ref([]);
const loading = ref(true);
const error = ref(null);
const busy = ref(false);
// What is open over the list: { kind, player?, invite? }
const dialog = ref(null);

const season = ref(props.seasonId);
// '' is everyone and 'none' the players without one. It starts on everyone, so
// those can be found, unless the team has a single age group.
const ageFilter = ref(
  props.teamAgeGroups.length === 1 ? props.teamAgeGroups[0].id : ''
);
const filterAges = computed(() =>
  props.teamAgeGroups.length ? props.teamAgeGroups : ageGroups.value || []
);
// The age group a new player starts with.
const chosenAge = computed(() =>
  typeof ageFilter.value === 'number' ? ageFilter.value : null
);
const visible = computed(() =>
  squad.value.filter(
    p =>
      ageFilter.value === '' || (p.age_group_id ?? 'none') === ageFilter.value
  )
);

// Only who is on screen counts as picked: nobody is changed unseen.
const ticked = ref([]);
const picked = computed(() =>
  visible.value.map(p => p.id).filter(id => ticked.value.includes(id))
);
const toggleAll = () => {
  ticked.value =
    picked.value.length === visible.value.length
      ? []
      : visible.value.map(p => p.id);
};
const bulkAge = ref(null);

// An answer for an earlier season must not land last.
let asked = 0;
const load = async () => {
  const mine = ++asked;
  error.value = null;
  try {
    const answer = await authStore.apiRequest(
      `${url}/roster?season_id=${season.value}`
    );
    if (mine === asked) squad.value = answer?.roster || [];
  } catch (err) {
    if (mine === asked)
      error.value = err.message || 'Could not load the squad.';
  } finally {
    if (mine === asked) loading.value = false;
  }
};
watch(season, () => {
  ticked.value = [];
  loading.value = true;
  load();
});
const saved = () => {
  dialog.value = null;
  return load();
};
const imported = ({ created, skipped }) => {
  tell(
    `Imported ${created} player${created === 1 ? '' : 's'}.` +
      (skipped ? ` Skipped ${skipped}: their shirt numbers are taken.` : '')
  );
  return saved();
};

// Redraws the table, so a list that was not saved shows its old choice again.
const tableKey = ref(0);
const assign = async (ids, ageGroupId) => {
  busy.value = true;
  try {
    await authStore.apiRequest(`${url}/players/age-group`, {
      method: 'PATCH',
      body: JSON.stringify({
        season_id: season.value,
        player_ids: ids,
        age_group_id: ageGroupId,
      }),
    });
    ticked.value = [];
    bulkAge.value = null;
    await load();
  } catch (err) {
    tell(err.message || 'Could not set the age group.', 'danger');
    tableKey.value++;
  } finally {
    busy.value = false;
  }
};

const remove = async player => {
  const yes = await ask({
    title: 'Remove from the squad?',
    message: `#${player.jersey_number} (${player.display_name}) will be removed from the squad.`,
    confirmText: 'Remove',
    danger: true,
  });
  if (!yes) return;
  try {
    await authStore.apiRequest(`${url}/roster/${player.id}`, {
      method: 'DELETE',
    });
    await load();
  } catch (err) {
    tell(err.message || 'Could not remove the player.', 'danger');
  }
};

const invite = async player => {
  // An invitation is for one age group; the server needs it.
  if (!player.age_group_id) {
    tell(
      `Set an age group for #${player.jersey_number} first, then invite them.`,
      'danger'
    );
    return;
  }
  try {
    const made = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/invites/team-manager/team-player`,
      {
        method: 'POST',
        body: JSON.stringify({
          invite_type: 'team_player',
          team_id: props.teamId,
          age_group_id: player.age_group_id,
          player_id: player.id,
        }),
      }
    );
    dialog.value = { kind: 'invite', player, invite: made };
  } catch (err) {
    tell(err.message || 'Could not create the invitation.', 'danger');
  }
};

onMounted(() => Promise.all([load(), loadSeasons(), loadAgeGroups()]));
</script>
