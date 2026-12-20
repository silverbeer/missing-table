<template>
  <div
    class="modal-overlay"
    @click="$emit('close')"
    data-testid="roster-manager-overlay"
  >
    <div
      class="modal-content roster-modal"
      @click.stop
      data-testid="roster-manager"
    >
      <!-- Header -->
      <div class="p-4 border-b border-line flex justify-between items-center">
        <h3 class="text-lg font-semibold text-fg">Squad: {{ teamName }}</h3>
        <button
          @click="$emit('close')"
          class="text-fg-muted hover:text-fg"
          data-testid="close-roster-button"
        >
          <svg
            class="w-6 h-6"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M6 18L18 6M6 6l12 12"
            />
          </svg>
        </button>
      </div>

      <!-- Action Bar -->
      <div class="p-4 border-b border-line flex justify-between items-center">
        <div class="flex items-center space-x-3">
          <!-- Season selector: roster is scoped to (team, season, age group).
               Defaults to the current season. -->
          <select
            v-model.number="selectedSeasonId"
            class="px-2 py-1 text-sm bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
            data-testid="roster-season-select"
          >
            <option v-for="s in seasons" :key="s.id" :value="s.id">
              {{ s.name }}
            </option>
          </select>
          <!-- Age-group filter: scope the roster to one squad of an
               umbrella team (e.g. IFA U15). -->
          <select
            v-model="ageGroupFilter"
            class="px-2 py-1 text-sm bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
            data-testid="roster-age-group-filter"
          >
            <option value="">All age groups</option>
            <option v-for="ag in ageGroupOptions" :key="ag.id" :value="ag.id">
              {{ ag.name }}
            </option>
            <option value="none">Unassigned</option>
          </select>
          <div class="text-sm text-fg-muted">
            {{ filteredRoster.length }} player{{
              filteredRoster.length !== 1 ? 's' : ''
            }}
          </div>
          <!-- Bulk age-group assignment (SB-69): shows when rows are selected -->
          <div
            v-if="selectedIds.length"
            class="flex items-center space-x-2"
            data-testid="bulk-age-group-bar"
          >
            <span class="text-sm text-fg-muted"
              >{{ selectedIds.length }} selected</span
            >
            <select
              v-model.number="bulkAgeGroupId"
              class="px-2 py-1 text-sm bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
              data-testid="bulk-age-group-select"
            >
              <option :value="null" disabled>Age group…</option>
              <option v-for="ag in ageGroups" :key="ag.id" :value="ag.id">
                {{ ag.name }}
              </option>
            </select>
            <button
              @click="assignSelected"
              :disabled="!bulkAgeGroupId || formLoading"
              class="px-3 py-1.5 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-md disabled:opacity-50"
              data-testid="assign-age-group-button"
            >
              {{ formLoading ? 'Assigning…' : 'Assign Age Group' }}
            </button>
          </div>
        </div>
        <div class="flex space-x-2">
          <button
            @click="showBulkImportModal = true"
            class="px-3 py-1.5 text-sm font-medium text-fg bg-surface-alt hover:bg-line rounded-md"
            data-testid="bulk-import-button"
          >
            Bulk Import
          </button>
          <button
            @click="showAddModal = true"
            class="px-3 py-1.5 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-md"
            data-testid="add-player-button"
          >
            + Add Player
          </button>
        </div>
      </div>

      <!-- Loading State -->
      <div
        v-if="loading"
        class="flex justify-center py-12"
        data-testid="roster-loading"
      >
        <div
          class="animate-spin rounded-full h-8 w-8 border-b-2 border-brand-600"
        ></div>
      </div>

      <!-- Error State -->
      <div
        v-else-if="error"
        class="m-4 bg-red-50 border border-red-200 rounded-md p-4"
        data-testid="roster-error"
      >
        <div class="text-red-800">{{ error }}</div>
      </div>

      <!-- Empty State -->
      <div
        v-else-if="filteredRoster.length === 0"
        class="p-8 text-center text-fg-muted"
        data-testid="roster-empty"
      >
        <div class="text-4xl mb-2">👤</div>
        <p v-if="roster.length === 0">No players in the squad yet</p>
        <p v-else>No players in this age group</p>
        <p class="text-sm mt-1">Add players individually or use bulk import</p>
      </div>

      <!-- Roster Table -->
      <div v-else class="overflow-x-auto" data-testid="roster-table-container">
        <table class="min-w-full divide-y divide-line">
          <thead class="bg-surface-alt">
            <tr>
              <th class="px-4 py-3 text-left w-10">
                <input
                  type="checkbox"
                  :checked="allSelected"
                  @change="toggleSelectAll"
                  class="rounded-sm border-line text-brand-600 focus:ring-brand-500"
                  title="Select all"
                  data-testid="select-all-checkbox"
                />
              </th>
              <th
                class="px-4 py-3 text-left text-xs font-medium text-fg-muted uppercase tracking-wider w-16"
              >
                #
              </th>
              <th
                class="px-4 py-3 text-left text-xs font-medium text-fg-muted uppercase tracking-wider"
              >
                Name
              </th>
              <th
                class="px-4 py-3 text-left text-xs font-medium text-fg-muted uppercase tracking-wider w-28"
              >
                Age Group
              </th>
              <th
                class="px-4 py-3 text-center text-xs font-medium text-fg-muted uppercase tracking-wider w-20"
              >
                Account
              </th>
              <th
                class="px-4 py-3 text-left text-xs font-medium text-fg-muted uppercase tracking-wider"
              >
                Positions
              </th>
              <th
                class="px-4 py-3 text-right text-xs font-medium text-fg-muted uppercase tracking-wider w-40"
              >
                Actions
              </th>
            </tr>
          </thead>
          <tbody class="bg-card divide-y divide-line">
            <tr
              v-for="player in filteredRoster"
              :key="player.id"
              :data-testid="`roster-row-${player.id}`"
            >
              <td class="px-4 py-3 whitespace-nowrap">
                <input
                  type="checkbox"
                  :value="player.id"
                  v-model="selectedIds"
                  class="rounded-sm border-line text-brand-600 focus:ring-brand-500"
                  :data-testid="`select-player-${player.id}`"
                />
              </td>
              <td class="px-4 py-3 whitespace-nowrap text-sm font-bold text-fg">
                {{ player.jersey_number }}
              </td>
              <td class="px-4 py-3 whitespace-nowrap text-sm text-fg">
                {{ player.display_name }}
              </td>
              <!-- Age-group badge + inline single-row quick-assign (SB-69) -->
              <td class="px-4 py-3 whitespace-nowrap text-sm">
                <select
                  :value="player.age_group_id ?? ''"
                  @change="event => quickAssign(player, event.target.value)"
                  :disabled="formLoading"
                  class="px-2 py-1 text-sm border rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  :class="
                    player.age_group_id
                      ? 'border-line text-fg bg-card'
                      : 'border-amber-300 text-amber-700 bg-amber-50'
                  "
                  :data-testid="`row-age-group-${player.id}`"
                >
                  <option value="">—</option>
                  <option v-for="ag in ageGroups" :key="ag.id" :value="ag.id">
                    {{ ag.name }}
                  </option>
                </select>
              </td>
              <td class="px-4 py-3 whitespace-nowrap text-center">
                <span
                  v-if="player.has_account"
                  class="text-green-600"
                  title="Linked to account"
                >
                  ✓
                </span>
                <span v-else class="text-fg-muted">—</span>
              </td>
              <td class="px-4 py-3 whitespace-nowrap text-sm text-fg-muted">
                <div class="flex flex-wrap gap-1">
                  <span
                    v-for="pos in player.positions || []"
                    :key="pos"
                    class="inline-flex items-center px-2 py-0.5 rounded-sm text-xs font-medium bg-surface-alt text-fg"
                  >
                    {{ pos }}
                  </span>
                </div>
              </td>
              <td
                class="px-4 py-3 whitespace-nowrap text-right text-sm font-medium space-x-2"
              >
                <button
                  @click="openEditModal(player)"
                  class="text-brand-600 hover:text-brand-900 dark:text-brand-300 dark:hover:text-brand-200"
                  title="Edit name/positions"
                  data-testid="edit-player-button"
                >
                  Edit
                </button>
                <button
                  @click="openChangeNumberModal(player)"
                  class="text-fg-muted hover:text-fg"
                  title="Change shirt number"
                  data-testid="change-number-button"
                >
                  #
                </button>
                <button
                  v-if="!player.has_account"
                  @click="createInvite(player)"
                  class="text-green-600 hover:text-green-900"
                  title="Send invite"
                  data-testid="send-invite-button"
                >
                  ✉
                </button>
                <button
                  @click="deletePlayer(player)"
                  class="text-red-600 hover:text-red-900"
                  title="Remove from roster"
                  data-testid="delete-player-button"
                >
                  ✕
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Add Player Modal -->
      <div
        v-if="showAddModal"
        class="modal-overlay inner-modal"
        @click="closeInnerModals"
        data-testid="add-player-modal-overlay"
      >
        <div
          class="modal-content inner-modal-content"
          @click.stop
          data-testid="add-player-modal"
        >
          <div class="p-6">
            <h4 class="text-lg font-medium text-fg mb-4">Add Player</h4>
            <form @submit.prevent="addPlayer" data-testid="add-player-form">
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2">
                  Shirt Number <span class="text-red-500">*</span>
                </label>
                <input
                  v-model.number="addForm.jersey_number"
                  type="number"
                  min="1"
                  max="99"
                  required
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  placeholder="1-99"
                  data-testid="jersey-number-input"
                />
              </div>
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2"
                  >First Name</label
                >
                <input
                  v-model="addForm.first_name"
                  type="text"
                  maxlength="100"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  placeholder="Optional"
                  data-testid="first-name-input"
                />
              </div>
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2"
                  >Last Name</label
                >
                <input
                  v-model="addForm.last_name"
                  type="text"
                  maxlength="100"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  placeholder="Optional"
                  data-testid="last-name-input"
                />
              </div>
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2"
                  >Age Group</label
                >
                <select
                  v-model="addForm.age_group_id"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  data-testid="add-player-age-group"
                >
                  <option :value="null">No age group</option>
                  <option v-for="ag in ageGroups" :key="ag.id" :value="ag.id">
                    {{ ag.name }}
                  </option>
                </select>
              </div>
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2"
                  >Positions</label
                >
                <PositionPicker v-model="addForm.positions" />
              </div>
              <div class="flex justify-end space-x-3">
                <button
                  type="button"
                  @click="closeInnerModals"
                  class="px-4 py-2 text-sm font-medium text-fg bg-surface-alt hover:bg-line rounded-md"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  :disabled="formLoading"
                  class="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-md disabled:opacity-50"
                  data-testid="save-player-button"
                >
                  {{ formLoading ? 'Adding...' : 'Add Player' }}
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>

      <!-- Edit Player Modal -->
      <div
        v-if="showEditModal"
        class="modal-overlay inner-modal"
        @click="closeInnerModals"
        data-testid="edit-player-modal-overlay"
      >
        <div
          class="modal-content inner-modal-content"
          @click.stop
          data-testid="edit-player-modal"
        >
          <div class="p-6">
            <h4 class="text-lg font-medium text-fg mb-4">
              Edit Player #{{ editingPlayer?.jersey_number }}
            </h4>
            <form @submit.prevent="updatePlayer" data-testid="edit-player-form">
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2"
                  >First Name</label
                >
                <input
                  v-model="editForm.first_name"
                  type="text"
                  maxlength="100"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  data-testid="edit-first-name-input"
                />
              </div>
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2"
                  >Last Name</label
                >
                <input
                  v-model="editForm.last_name"
                  type="text"
                  maxlength="100"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  data-testid="edit-last-name-input"
                />
              </div>
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2"
                  >Positions</label
                >
                <PositionPicker v-model="editForm.positions" />
              </div>
              <div class="flex justify-end space-x-3">
                <button
                  type="button"
                  @click="closeInnerModals"
                  class="px-4 py-2 text-sm font-medium text-fg bg-surface-alt hover:bg-line rounded-md"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  :disabled="formLoading"
                  class="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-md disabled:opacity-50"
                  data-testid="update-player-button"
                >
                  {{ formLoading ? 'Saving...' : 'Save Changes' }}
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>

      <!-- Change Number Modal -->
      <div
        v-if="showChangeNumberModal"
        class="modal-overlay inner-modal"
        @click="closeInnerModals"
        data-testid="change-number-modal-overlay"
      >
        <div
          class="modal-content inner-modal-content"
          @click.stop
          data-testid="change-number-modal"
        >
          <div class="p-6">
            <h4 class="text-lg font-medium text-fg mb-4">
              Change Shirt Number
            </h4>
            <p class="text-sm text-fg-muted mb-4">
              Current: #{{ editingPlayer?.jersey_number }} ({{
                editingPlayer?.display_name
              }})
            </p>
            <form
              @submit.prevent="changeJerseyNumber"
              data-testid="change-number-form"
            >
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2">
                  New Number <span class="text-red-500">*</span>
                </label>
                <input
                  v-model.number="newJerseyNumber"
                  type="number"
                  min="1"
                  max="99"
                  required
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  data-testid="new-jersey-number-input"
                />
              </div>
              <div class="flex justify-end space-x-3">
                <button
                  type="button"
                  @click="closeInnerModals"
                  class="px-4 py-2 text-sm font-medium text-fg bg-surface-alt hover:bg-line rounded-md"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  :disabled="formLoading"
                  class="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-md disabled:opacity-50"
                  data-testid="confirm-change-number-button"
                >
                  {{ formLoading ? 'Changing...' : 'Change Number' }}
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>

      <!-- Bulk Import Modal -->
      <div
        v-if="showBulkImportModal"
        class="modal-overlay inner-modal"
        @click="closeInnerModals"
        data-testid="bulk-import-modal-overlay"
      >
        <div
          class="modal-content inner-modal-content"
          @click.stop
          data-testid="bulk-import-modal"
        >
          <div class="p-6">
            <h4 class="text-lg font-medium text-fg mb-4">
              Bulk Import Players
            </h4>
            <p class="text-sm text-fg-muted mb-4">
              One player per line: a shirt number, optionally followed by last
              and first name (e.g. <code>7, Smith, Gabe</code>). Names can be
              added later.
            </p>
            <form @submit.prevent="bulkImport" data-testid="bulk-import-form">
              <div class="mb-4">
                <label class="block text-sm font-medium text-fg mb-2"
                  >Age Group</label
                >
                <select
                  v-model="bulkImportAgeGroupId"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  data-testid="bulk-import-age-group"
                >
                  <option :value="null">No age group</option>
                  <option v-for="ag in ageGroups" :key="ag.id" :value="ag.id">
                    {{ ag.name }}
                  </option>
                </select>
                <p class="mt-1 text-xs text-fg-muted">
                  Shirt numbers are unique within an age group — umbrella clubs
                  can reuse numbers across squads.
                </p>
              </div>
              <div class="mb-4">
                <textarea
                  v-model="bulkImportText"
                  rows="8"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500 font-mono"
                  placeholder="1&#10;7, Smith, Gabe&#10;10, Jones&#10;11&#10;23"
                  data-testid="bulk-import-textarea"
                ></textarea>
              </div>
              <div class="flex justify-end space-x-3">
                <button
                  type="button"
                  @click="closeInnerModals"
                  class="px-4 py-2 text-sm font-medium text-fg bg-surface-alt hover:bg-line rounded-md"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  :disabled="formLoading || !bulkImportText.trim()"
                  class="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-md disabled:opacity-50"
                  data-testid="confirm-bulk-import-button"
                >
                  {{ formLoading ? 'Importing...' : 'Import Players' }}
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>

      <!-- Invite Created Modal -->
      <div
        v-if="showInviteModal"
        class="modal-overlay inner-modal"
        @click="closeInnerModals"
        data-testid="invite-created-modal-overlay"
      >
        <div
          class="modal-content inner-modal-content"
          @click.stop
          data-testid="invite-created-modal"
        >
          <div class="p-6 text-center">
            <div class="text-4xl mb-4">✉️</div>
            <h4 class="text-lg font-medium text-fg mb-2">Invite Created!</h4>
            <p class="text-sm text-fg-muted mb-4">
              Share this code with #{{ invitePlayer?.jersey_number }}:
            </p>
            <div class="bg-surface-alt rounded-lg p-4 mb-4">
              <code
                class="text-lg font-mono font-bold text-brand-600 dark:text-brand-300"
                >{{ inviteCode }}</code
              >
            </div>
            <button
              @click="copyInviteCode"
              class="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-md mr-2"
            >
              Copy Code
            </button>
            <button
              @click="closeInnerModals"
              class="px-4 py-2 text-sm font-medium text-fg bg-surface-alt hover:bg-line rounded-md"
            >
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import PositionPicker from '@/components/shared/PositionPicker.vue';

export default {
  name: 'RosterManager',
  components: {
    PositionPicker,
  },
  props: {
    teamId: {
      type: Number,
      required: true,
    },
    teamName: {
      type: String,
      required: true,
    },
    seasonId: {
      type: Number,
      required: true,
    },
    ageGroupId: {
      type: Number,
      default: null,
    },
    // Age groups this team actually fields (from team.age_groups). When
    // provided, the age-group filter/selectors are scoped to these instead
    // of every age group globally.
    teamAgeGroups: {
      type: Array,
      default: () => [],
    },
  },
  emits: ['close'],
  setup(props) {
    const authStore = useAuthStore();

    // State
    const roster = ref([]);
    const loading = ref(false);
    const formLoading = ref(false);
    const error = ref(null);

    // Modal states
    const showAddModal = ref(false);
    const showEditModal = ref(false);
    const showChangeNumberModal = ref(false);
    const showBulkImportModal = ref(false);
    const showInviteModal = ref(false);

    // Form data
    const addForm = ref({
      jersey_number: null,
      first_name: '',
      last_name: '',
      positions: [],
      age_group_id: props.ageGroupId ?? null,
    });

    const editForm = ref({
      first_name: '',
      last_name: '',
      positions: [],
    });

    const editingPlayer = ref(null);
    const newJerseyNumber = ref(null);
    const bulkImportText = ref('');
    const bulkImportAgeGroupId = ref(props.ageGroupId ?? null);
    const inviteCode = ref('');
    const invitePlayer = ref(null);

    // Season selector: default to the season AdminTeams considers current
    // (newest); the roster is scoped to (team, season, age group).
    const seasons = ref([]);
    const selectedSeasonId = ref(props.seasonId);

    // Age-group assignment (SB-69)
    const ageGroups = ref([]);
    const selectedIds = ref([]);
    const bulkAgeGroupId = ref(null);

    // Age-group filter: scope the visible roster to one squad of an umbrella
    // team. '' = all, 'none' = players with no age group, else the id.
    // Default to "All" (so untagged players stay visible and can be assigned),
    // except when the team fields exactly one age group.
    const ageGroupFilter = ref(
      props.teamAgeGroups.length === 1 ? props.teamAgeGroups[0].id : ''
    );

    // Selector options: the team's fielded age groups when known, else the
    // global list fetched from /api/age-groups.
    const ageGroupOptions = computed(() =>
      props.teamAgeGroups.length ? props.teamAgeGroups : ageGroups.value
    );

    const filteredRoster = computed(() => {
      if (ageGroupFilter.value === '') return roster.value;
      if (ageGroupFilter.value === 'none') {
        return roster.value.filter(p => p.age_group_id == null);
      }
      return roster.value.filter(
        p => p.age_group_id === Number(ageGroupFilter.value)
      );
    });

    // Keep Add Player / Bulk Import defaulting to the chosen squad.
    const currentFilterAgeGroupId = computed(() => {
      const v = ageGroupFilter.value;
      return v === '' || v === 'none' ? null : Number(v);
    });
    watch(currentFilterAgeGroupId, id => {
      addForm.value.age_group_id = id;
      bulkImportAgeGroupId.value = id;
    });
    // Seed the add/bulk defaults from the initial filter value.
    addForm.value.age_group_id = currentFilterAgeGroupId.value;
    bulkImportAgeGroupId.value = currentFilterAgeGroupId.value;

    const allSelected = computed(
      () =>
        filteredRoster.value.length > 0 &&
        filteredRoster.value.every(p => selectedIds.value.includes(p.id))
    );

    // Fetch roster data
    const fetchRoster = async () => {
      try {
        loading.value = true;
        error.value = null;
        const response = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/teams/${props.teamId}/roster?season_id=${selectedSeasonId.value}`,
          { method: 'GET' }
        );
        roster.value = response.roster || [];
      } catch (err) {
        error.value = err.message || 'Failed to load squad';
        console.error('Error fetching roster:', err);
      } finally {
        loading.value = false;
      }
    };

    // Fetch age groups for the assignment dropdowns (SB-69)
    const fetchAgeGroups = async () => {
      try {
        ageGroups.value = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/age-groups`,
          { method: 'GET' }
        );
      } catch (err) {
        console.error('Error fetching age groups:', err);
      }
    };

    const fetchSeasons = async () => {
      try {
        seasons.value = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/seasons`,
          { method: 'GET' }
        );
      } catch (err) {
        console.error('Error fetching seasons:', err);
      }
    };

    // Refetch the roster when the season changes.
    watch(selectedSeasonId, () => {
      selectedIds.value = [];
      fetchRoster();
    });

    // Select-all toggle for the bulk assignment (SB-69) — scoped to the
    // currently visible (filtered) rows.
    const toggleSelectAll = () => {
      selectedIds.value = allSelected.value
        ? []
        : filteredRoster.value.map(p => p.id);
    };

    // Assign an age group to a set of players via the bulk endpoint (SB-69)
    const assignAgeGroup = async (ids, ageGroupId) => {
      try {
        formLoading.value = true;
        error.value = null;

        await authStore.apiRequest(
          `${getApiBaseUrl()}/api/teams/${props.teamId}/players/age-group`,
          {
            method: 'PATCH',
            body: JSON.stringify({
              season_id: selectedSeasonId.value,
              player_ids: ids,
              age_group_id: ageGroupId,
            }),
          }
        );

        await fetchRoster();
        selectedIds.value = [];
        bulkAgeGroupId.value = null;
      } catch (err) {
        error.value = err.message || 'Failed to assign age group';
      } finally {
        formLoading.value = false;
      }
    };

    // Apply the chosen age group to all checked players
    const assignSelected = () => {
      if (bulkAgeGroupId.value && selectedIds.value.length) {
        assignAgeGroup([...selectedIds.value], bulkAgeGroupId.value);
      }
    };

    // Single-row quick assign from the inline dropdown
    const quickAssign = (player, value) => {
      const ageGroupId = Number(value);
      if (ageGroupId) {
        assignAgeGroup([player.id], ageGroupId);
      }
    };

    // Add a single player
    const addPlayer = async () => {
      try {
        formLoading.value = true;
        error.value = null;

        const playerData = {
          jersey_number: addForm.value.jersey_number,
          first_name: addForm.value.first_name || null,
          last_name: addForm.value.last_name || null,
          positions:
            addForm.value.positions.length > 0 ? addForm.value.positions : null,
          season_id: selectedSeasonId.value,
          age_group_id: addForm.value.age_group_id ?? null,
        };

        await authStore.apiRequest(
          `${getApiBaseUrl()}/api/teams/${props.teamId}/roster`,
          {
            method: 'POST',
            body: JSON.stringify(playerData),
          }
        );

        await fetchRoster();
        closeInnerModals();
        resetAddForm();
      } catch (err) {
        error.value = err.message || 'Failed to add player';
      } finally {
        formLoading.value = false;
      }
    };

    // Update player name/positions
    const updatePlayer = async () => {
      if (!editingPlayer.value) return;

      try {
        formLoading.value = true;
        error.value = null;

        const updateData = {
          first_name: editForm.value.first_name || null,
          last_name: editForm.value.last_name || null,
          // Always send the array: [] clears positions (null would mean
          // "keep current" to the backend, silently ignoring a clear).
          positions: editForm.value.positions,
        };

        await authStore.apiRequest(
          `${getApiBaseUrl()}/api/teams/${props.teamId}/roster/${editingPlayer.value.id}`,
          {
            method: 'PUT',
            body: JSON.stringify(updateData),
          }
        );

        await fetchRoster();
        closeInnerModals();
      } catch (err) {
        error.value = err.message || 'Failed to update player';
      } finally {
        formLoading.value = false;
      }
    };

    // Change shirt number
    const changeJerseyNumber = async () => {
      if (!editingPlayer.value || !newJerseyNumber.value) return;

      try {
        formLoading.value = true;
        error.value = null;

        await authStore.apiRequest(
          `${getApiBaseUrl()}/api/teams/${props.teamId}/roster/${editingPlayer.value.id}/number`,
          {
            method: 'PUT',
            body: JSON.stringify({ new_number: newJerseyNumber.value }),
          }
        );

        await fetchRoster();
        closeInnerModals();
      } catch (err) {
        error.value = err.message || 'Failed to change shirt number';
      } finally {
        formLoading.value = false;
      }
    };

    // Delete player
    const deletePlayer = async player => {
      if (
        !confirm(
          `Remove #${player.jersey_number} (${player.display_name}) from the squad?`
        )
      ) {
        return;
      }

      try {
        error.value = null;
        await authStore.apiRequest(
          `${getApiBaseUrl()}/api/teams/${props.teamId}/roster/${player.id}`,
          { method: 'DELETE' }
        );
        await fetchRoster();
      } catch (err) {
        error.value = err.message || 'Failed to remove player';
      }
    };

    // Bulk import players
    const bulkImport = async () => {
      try {
        formLoading.value = true;
        error.value = null;

        // Parse lines: "7" or "7, Lastname" or "7, Lastname, Firstname"
        const players = bulkImportText.value
          .split('\n')
          .map(line => line.trim())
          .filter(Boolean)
          .map(line => {
            const [numPart, lastName, firstName] = line
              .split(',')
              .map(s => s.trim());
            const num = parseInt(numPart);
            if (isNaN(num) || num < 1 || num > 99) return null;
            const entry = { jersey_number: num };
            if (lastName) entry.last_name = lastName;
            if (firstName) entry.first_name = firstName;
            return entry;
          })
          .filter(Boolean);

        if (players.length === 0) {
          error.value = 'No valid shirt numbers found';
          formLoading.value = false;
          return;
        }

        const response = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/teams/${props.teamId}/roster/bulk`,
          {
            method: 'POST',
            body: JSON.stringify({
              season_id: selectedSeasonId.value,
              age_group_id: bulkImportAgeGroupId.value ?? null,
              players: players,
            }),
          }
        );

        const created = response.created_count || 0;
        const skipped = response.skipped_count || 0;

        if (skipped > 0) {
          alert(
            `Imported ${created} players. Skipped ${skipped} (already exist).`
          );
        }

        await fetchRoster();
        closeInnerModals();
        bulkImportText.value = '';
      } catch (err) {
        error.value = err.message || 'Failed to import players';
      } finally {
        formLoading.value = false;
      }
    };

    // Create invite for a player
    const createInvite = async player => {
      try {
        error.value = null;

        const inviteData = {
          invite_type: 'team_player',
          team_id: props.teamId,
          age_group_id: props.ageGroupId,
          player_id: player.id,
        };

        const response = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/invites/team-manager/team-player`,
          {
            method: 'POST',
            body: JSON.stringify(inviteData),
          }
        );

        inviteCode.value = response.invite_code;
        invitePlayer.value = player;
        showInviteModal.value = true;
      } catch (err) {
        error.value = err.message || 'Failed to create invite';
      }
    };

    // Copy invite code to clipboard
    const copyInviteCode = async () => {
      try {
        await navigator.clipboard.writeText(inviteCode.value);
        alert('Invite code copied!');
      } catch (err) {
        console.error('Failed to copy:', err);
      }
    };

    // Modal helpers
    const openEditModal = player => {
      editingPlayer.value = player;
      editForm.value = {
        first_name: player.first_name || '',
        last_name: player.last_name || '',
        positions: player.positions ? [...player.positions] : [],
      };
      showEditModal.value = true;
    };

    const openChangeNumberModal = player => {
      editingPlayer.value = player;
      newJerseyNumber.value = player.jersey_number;
      showChangeNumberModal.value = true;
    };

    const closeInnerModals = () => {
      showAddModal.value = false;
      showEditModal.value = false;
      showChangeNumberModal.value = false;
      showBulkImportModal.value = false;
      showInviteModal.value = false;
      editingPlayer.value = null;
      newJerseyNumber.value = null;
    };

    const resetAddForm = () => {
      addForm.value = {
        jersey_number: null,
        first_name: '',
        last_name: '',
        positions: [],
        // Default to the age group currently being filtered/managed.
        age_group_id: currentFilterAgeGroupId.value,
      };
    };

    // Initialize
    onMounted(() => {
      fetchRoster();
      fetchAgeGroups();
      fetchSeasons();
    });

    return {
      roster,
      loading,
      formLoading,
      error,
      showAddModal,
      showEditModal,
      showChangeNumberModal,
      showBulkImportModal,
      showInviteModal,
      addForm,
      editForm,
      editingPlayer,
      newJerseyNumber,
      bulkImportText,
      bulkImportAgeGroupId,
      inviteCode,
      invitePlayer,
      seasons,
      selectedSeasonId,
      ageGroups,
      ageGroupFilter,
      ageGroupOptions,
      filteredRoster,
      selectedIds,
      bulkAgeGroupId,
      allSelected,
      toggleSelectAll,
      assignSelected,
      quickAssign,
      fetchRoster,
      addPlayer,
      updatePlayer,
      changeJerseyNumber,
      deletePlayer,
      bulkImport,
      createInvite,
      copyInviteCode,
      openEditModal,
      openChangeNumberModal,
      closeInnerModals,
    };
  },
};
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: rgba(0, 0, 0, 0.5);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: var(--z-overlay);
}

.modal-content {
  background: rgb(var(--color-card));
  border-radius: 8px;
  max-width: 800px;
  width: 95%;
  max-height: 90vh;
  overflow-y: auto;
}

.roster-modal {
  max-width: 900px;
}

.inner-modal {
  z-index: var(--z-overlay-top);
}

.inner-modal-content {
  max-width: 500px;
}
</style>
