<template>
  <div class="space-y-4">
    <!-- Error display -->
    <div
      v-if="error"
      class="bg-red-900/30 border border-red-700 text-red-300 text-sm px-3 py-2 rounded-sm"
    >
      {{ error }}
    </div>

    <!-- Read-only notice -->
    <div
      v-if="!canEdit"
      class="bg-slate-700/50 text-slate-400 text-xs px-3 py-2 rounded-sm text-center"
    >
      View only - you can only edit stats for your own team.
    </div>

    <!-- Goals Section -->
    <div>
      <h4 class="text-slate-300 text-sm font-semibold mb-2">Goals</h4>

      <!-- Existing goals -->
      <div v-if="goalEvents.length" class="space-y-1 mb-2">
        <div
          v-for="event in goalEvents"
          :key="event.id"
          class="flex items-center justify-between bg-slate-700/50 px-3 py-1.5 rounded-sm text-sm"
        >
          <span class="text-white">
            <span class="text-yellow-400 font-medium">{{
              formatMinute(event)
            }}</span>
            {{ event.player_name || 'Unknown' }}
          </span>
          <button
            v-if="canEdit"
            @click="$emit('remove-goal', event.id)"
            class="text-red-400 hover:text-red-300 text-xs px-1.5 py-0.5 rounded-sm hover:bg-red-900/30"
          >
            Remove
          </button>
        </div>
      </div>
      <div v-else class="text-slate-500 text-xs mb-2">No goals recorded.</div>

      <!-- Add goal form -->
      <div v-if="canEdit" class="flex flex-wrap gap-2 items-end">
        <div class="flex-1 min-w-[120px]">
          <label class="text-slate-400 text-xs block mb-1">Player</label>
          <select
            v-if="roster.length > 0"
            v-model="goalForm.player_id"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          >
            <option value="">Select player</option>
            <option v-for="p in roster" :key="p.id" :value="p.id">
              #{{ p.jersey_number }}
              {{
                p.display_name ||
                `${p.first_name || ''} ${p.last_name || ''}`.trim() ||
                `#${p.jersey_number}`
              }}
            </option>
          </select>
          <input
            v-else
            v-model="goalForm.player_name"
            type="text"
            placeholder="Enter player name"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          />
        </div>
        <div v-if="canPickAssist" class="flex-1 min-w-[120px]">
          <label class="text-slate-400 text-xs block mb-1">Assist</label>
          <select
            v-model="goalForm.assist_player_id"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          >
            <option value="">No assist</option>
            <option v-for="p in assistRosterOptions" :key="p.id" :value="p.id">
              #{{ p.jersey_number }}
              {{
                p.display_name ||
                `${p.first_name || ''} ${p.last_name || ''}`.trim() ||
                `#${p.jersey_number}`
              }}
            </option>
          </select>
        </div>
        <div class="w-20">
          <label class="text-slate-400 text-xs block mb-1">Minute</label>
          <input
            v-model.number="goalForm.match_minute"
            type="number"
            min="1"
            max="130"
            placeholder="Min"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          />
        </div>
        <div class="w-16">
          <label class="text-slate-400 text-xs block mb-1">+ET</label>
          <input
            v-model.number="goalForm.extra_time"
            type="number"
            min="1"
            placeholder=""
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          />
        </div>
        <button
          @click="submitGoal"
          :disabled="!canSubmitGoal || !goalForm.match_minute"
          class="px-3 py-1.5 bg-green-600 hover:bg-green-500 disabled:bg-slate-600 disabled:text-slate-400 text-white text-sm rounded-sm font-medium transition-colors"
        >
          Add
        </button>
      </div>
    </div>

    <!-- Substitutions Section -->
    <div>
      <h4 class="text-slate-300 text-sm font-semibold mb-2">Substitutions</h4>

      <!-- Existing subs -->
      <div v-if="subEvents.length" class="space-y-1 mb-2">
        <div
          v-for="event in subEvents"
          :key="event.id"
          class="flex items-center justify-between bg-slate-700/50 px-3 py-1.5 rounded-sm text-sm"
        >
          <span class="text-white">
            <span class="text-yellow-400 font-medium">{{
              formatMinute(event)
            }}</span>
            {{ event.message }}
          </span>
          <button
            v-if="canEdit"
            @click="$emit('remove-substitution', event.id)"
            class="text-red-400 hover:text-red-300 text-xs px-1.5 py-0.5 rounded-sm hover:bg-red-900/30"
          >
            Remove
          </button>
        </div>
      </div>
      <div v-else class="text-slate-500 text-xs mb-2">
        No substitutions recorded.
      </div>

      <!-- Add substitution form -->
      <div v-if="canEdit" class="flex flex-wrap gap-2 items-end">
        <div class="flex-1 min-w-[120px]">
          <label class="text-slate-400 text-xs block mb-1">Player On</label>
          <select
            v-model="subForm.player_in_id"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          >
            <option value="">Select player</option>
            <option v-for="p in roster" :key="p.id" :value="p.id">
              #{{ p.jersey_number }}
              {{
                p.display_name ||
                `${p.first_name || ''} ${p.last_name || ''}`.trim() ||
                `#${p.jersey_number}`
              }}
            </option>
          </select>
        </div>
        <div class="flex-1 min-w-[120px]">
          <label class="text-slate-400 text-xs block mb-1">Player Off</label>
          <select
            v-model="subForm.player_out_id"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          >
            <option value="">Select player</option>
            <option v-for="p in roster" :key="p.id" :value="p.id">
              #{{ p.jersey_number }}
              {{
                p.display_name ||
                `${p.first_name || ''} ${p.last_name || ''}`.trim() ||
                `#${p.jersey_number}`
              }}
            </option>
          </select>
        </div>
        <div class="w-20">
          <label class="text-slate-400 text-xs block mb-1">Minute</label>
          <input
            v-model.number="subForm.match_minute"
            type="number"
            min="1"
            max="130"
            placeholder="Min"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          />
        </div>
        <div class="w-16">
          <label class="text-slate-400 text-xs block mb-1">+ET</label>
          <input
            v-model.number="subForm.extra_time"
            type="number"
            min="1"
            placeholder=""
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          />
        </div>
        <button
          @click="submitSubstitution"
          :disabled="
            !subForm.player_in_id ||
            !subForm.player_out_id ||
            !subForm.match_minute
          "
          class="px-3 py-1.5 bg-brand-600 hover:bg-brand-500 disabled:bg-slate-600 disabled:text-slate-400 text-white text-sm rounded-sm font-medium transition-colors"
        >
          Add
        </button>
      </div>
    </div>

    <!-- Cards Section -->
    <div>
      <h4 class="text-slate-300 text-sm font-semibold mb-2">Cards</h4>

      <!-- Existing cards -->
      <div v-if="cardEvents.length" class="space-y-1 mb-2">
        <div
          v-for="event in cardEvents"
          :key="event.id"
          class="flex items-center justify-between bg-slate-700/50 px-3 py-1.5 rounded-sm text-sm"
        >
          <span class="text-white">
            <span class="text-yellow-400 font-medium">{{
              formatMinute(event)
            }}</span>
            <svg
              width="12"
              height="16"
              viewBox="0 0 24 24"
              class="inline-block align-middle mx-1"
            >
              <rect
                x="4"
                width="16"
                height="24"
                rx="2"
                :fill="event.event_type === 'red_card' ? '#EA3323' : '#FBBF24'"
              />
            </svg>
            {{ event.player_name || 'Unknown' }}
          </span>
          <button
            v-if="canEdit"
            @click="$emit('remove-card', event.id)"
            class="text-red-400 hover:text-red-300 text-xs px-1.5 py-0.5 rounded-sm hover:bg-red-900/30"
          >
            Remove
          </button>
        </div>
      </div>
      <div v-else class="text-slate-500 text-xs mb-2">No cards recorded.</div>

      <!-- Add card form -->
      <div v-if="canEdit" class="flex flex-wrap gap-2 items-end">
        <div class="flex-1 min-w-[120px]">
          <label class="text-slate-400 text-xs block mb-1">Player</label>
          <select
            v-if="roster.length > 0"
            v-model="cardForm.player_id"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          >
            <option value="">Select player</option>
            <option v-for="p in roster" :key="p.id" :value="p.id">
              #{{ p.jersey_number }}
              {{
                p.display_name ||
                `${p.first_name || ''} ${p.last_name || ''}`.trim() ||
                `#${p.jersey_number}`
              }}
            </option>
          </select>
          <input
            v-else
            v-model="cardForm.player_name"
            type="text"
            placeholder="Enter player name"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          />
        </div>
        <div class="w-24">
          <label class="text-slate-400 text-xs block mb-1">Card</label>
          <select
            v-model="cardForm.card_type"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          >
            <option value="yellow_card">Yellow</option>
            <option value="red_card">Red</option>
          </select>
        </div>
        <div class="w-20">
          <label class="text-slate-400 text-xs block mb-1">Minute</label>
          <input
            v-model.number="cardForm.match_minute"
            type="number"
            min="1"
            max="130"
            placeholder="Min"
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          />
        </div>
        <div class="w-16">
          <label class="text-slate-400 text-xs block mb-1">+ET</label>
          <input
            v-model.number="cardForm.extra_time"
            type="number"
            min="1"
            placeholder=""
            class="w-full bg-slate-700 text-white text-sm rounded-sm px-2 py-1.5 border border-slate-600"
          />
        </div>
        <button
          @click="submitCard"
          :disabled="!canSubmitCard || !cardForm.match_minute"
          class="px-3 py-1.5 bg-orange-600 hover:bg-orange-500 disabled:bg-slate-600 disabled:text-slate-400 text-white text-sm rounded-sm font-medium transition-colors"
        >
          Add
        </button>
      </div>
    </div>

    <!-- Player Stats Section -->
    <div>
      <h4 class="text-slate-300 text-sm font-semibold mb-2">Player Stats</h4>

      <div v-if="playerStats.length" class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="text-slate-400 text-xs border-b border-slate-700">
              <th class="text-left py-1.5 px-2">#</th>
              <th class="text-left py-1.5 px-2">Name</th>
              <th class="text-center py-1.5 px-2">Started</th>
              <th class="text-center py-1.5 px-2">Played</th>
              <th class="text-center py-1.5 px-2">Min</th>
              <th class="text-center py-1.5 px-2">Goals</th>
              <th class="text-center py-1.5 px-2">YC</th>
              <th class="text-center py-1.5 px-2">RC</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="player in editableStats"
              :key="player.player_id"
              class="border-b border-slate-700/50"
            >
              <td class="py-1.5 px-2 text-slate-400">
                {{ player.jersey_number }}
              </td>
              <td class="py-1.5 px-2 text-white">
                {{ playerDisplayName(player) }}
              </td>
              <td class="text-center py-1.5 px-2">
                <input
                  v-if="canEdit"
                  type="checkbox"
                  v-model="player.started"
                  @change="onStartedChanged(player)"
                  class="rounded-sm bg-slate-700 border-slate-600 text-brand-500"
                />
                <span v-else class="text-slate-300">{{
                  player.started ? 'Y' : '-'
                }}</span>
              </td>
              <td class="text-center py-1.5 px-2">
                <input
                  v-if="canEdit"
                  type="checkbox"
                  v-model="player.played"
                  :disabled="player.started"
                  class="rounded-sm bg-slate-700 border-slate-600 text-green-500 disabled:opacity-50"
                />
                <span v-else class="text-slate-300">{{
                  player.played ? 'Y' : '-'
                }}</span>
              </td>
              <td class="text-center py-1.5 px-2">
                <input
                  v-if="canEdit"
                  type="number"
                  v-model.number="player.minutes_played"
                  min="0"
                  max="130"
                  class="w-14 bg-slate-700 text-white text-sm text-center rounded-sm px-1 py-0.5 border border-slate-600"
                />
                <span v-else class="text-slate-300">{{
                  player.minutes_played
                }}</span>
              </td>
              <td class="text-center py-1.5 px-2 text-slate-300">
                {{ player.goals }}
              </td>
              <td class="text-center py-1.5 px-2">
                <input
                  v-if="canEdit"
                  type="number"
                  v-model.number="player.yellow_cards"
                  min="0"
                  max="2"
                  class="w-10 bg-slate-700 text-yellow-400 text-sm text-center rounded-sm px-1 py-0.5 border border-slate-600"
                />
                <span v-else class="text-slate-300">{{
                  player.yellow_cards || 0
                }}</span>
              </td>
              <td class="text-center py-1.5 px-2">
                <input
                  v-if="canEdit"
                  type="checkbox"
                  v-model="player.red_card"
                  class="rounded-sm bg-slate-700 border-slate-600 text-red-500"
                />
                <span v-else class="text-slate-300">{{
                  player.red_card ? 'Y' : '-'
                }}</span>
              </td>
            </tr>
          </tbody>
        </table>

        <div v-if="canEdit" class="mt-3 flex justify-end">
          <button
            @click="submitStats"
            :disabled="saving"
            class="px-4 py-2 bg-brand-600 hover:bg-brand-500 disabled:bg-slate-600 disabled:text-slate-400 text-white text-sm rounded-sm font-medium transition-colors"
          >
            {{ saving ? 'Saving...' : 'Save Player Stats' }}
          </button>
        </div>
      </div>
      <div v-else class="text-slate-500 text-xs">
        No squad players found for this team.
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch } from 'vue';

export default {
  name: 'TeamStatsPanel',
  props: {
    teamId: { type: Number, required: true },
    teamName: { type: String, default: '' },
    roster: { type: Array, default: () => [] },
    events: { type: Array, default: () => [] },
    playerStats: { type: Array, default: () => [] },
    canEdit: { type: Boolean, default: false },
    saving: { type: Boolean, default: false },
    error: { type: String, default: null },
  },
  emits: [
    'add-goal',
    'remove-goal',
    'add-substitution',
    'remove-substitution',
    'add-card',
    'remove-card',
    'save-stats',
  ],
  setup(props, { emit }) {
    // Goal form
    const goalForm = ref({
      player_id: '',
      player_name: '',
      assist_player_id: '',
      match_minute: null,
      extra_time: null,
    });

    // Card form
    const cardForm = ref({
      player_id: '',
      player_name: '',
      card_type: 'yellow_card',
      match_minute: null,
      extra_time: null,
    });

    // Substitution form
    const subForm = ref({
      player_in_id: '',
      player_out_id: '',
      match_minute: null,
      extra_time: null,
    });

    // Editable copy of player stats
    const editableStats = ref([]);

    // Sync editable stats when playerStats prop changes
    watch(
      () => props.playerStats,
      newStats => {
        editableStats.value = newStats.map(s => ({
          ...s,
          yellow_cards: s.yellow_cards || 0,
          red_card: (s.red_cards || 0) > 0,
        }));
      },
      { immediate: true, deep: true }
    );

    // Filtered events
    const goalEvents = computed(() =>
      props.events
        .filter(e => e.event_type === 'goal')
        .sort((a, b) => (a.match_minute || 0) - (b.match_minute || 0))
    );

    const subEvents = computed(() =>
      props.events
        .filter(e => e.event_type === 'substitution')
        .sort((a, b) => (a.match_minute || 0) - (b.match_minute || 0))
    );

    const cardEvents = computed(() =>
      props.events
        .filter(e => ['red_card', 'yellow_card'].includes(e.event_type))
        .sort((a, b) => (a.match_minute || 0) - (b.match_minute || 0))
    );

    function formatMinute(event) {
      if (!event.match_minute) return '';
      if (event.extra_time) {
        return `${event.match_minute}+${event.extra_time}'`;
      }
      return `${event.match_minute}'`;
    }

    function playerDisplayName(player) {
      const name =
        `${player.first_name || ''} ${player.last_name || ''}`.trim();
      return name || `#${player.jersey_number}`;
    }

    const canSubmitGoal = computed(() => {
      if (props.roster.length > 0) return !!goalForm.value.player_id;
      return !!goalForm.value.player_name.trim();
    });

    // The scorer can't assist their own goal — the API rejects it, so keep them
    // out of the options instead of erroring after the fact.
    const assistRosterOptions = computed(() =>
      props.roster.filter(p => p.id !== goalForm.value.player_id)
    );

    // Only a roster scorer can carry an assist: the API takes a player id, and
    // a free-text scorer has none.
    const canPickAssist = computed(
      () => !!goalForm.value.player_id && assistRosterOptions.value.length > 0
    );

    // A scorer change can leave the assist pointing at the new scorer, which
    // the API would reject.
    watch(
      () => goalForm.value.player_id,
      newVal => {
        if (!newVal || goalForm.value.assist_player_id === newVal) {
          goalForm.value.assist_player_id = '';
        }
      }
    );

    const canSubmitCard = computed(() => {
      if (props.roster.length > 0) return !!cardForm.value.player_id;
      return !!cardForm.value.player_name.trim();
    });

    function submitGoal() {
      const data = {
        team_id: props.teamId,
        match_minute: goalForm.value.match_minute,
      };
      if (goalForm.value.player_id) {
        data.player_id = goalForm.value.player_id;
      } else {
        data.player_name = goalForm.value.player_name.trim();
      }
      if (goalForm.value.extra_time) {
        data.extra_time = goalForm.value.extra_time;
      }
      if (goalForm.value.player_id && goalForm.value.assist_player_id) {
        data.assist_player_id = goalForm.value.assist_player_id;
      }
      emit('add-goal', data);
      goalForm.value = {
        player_id: '',
        player_name: '',
        assist_player_id: '',
        match_minute: null,
        extra_time: null,
      };
    }

    function submitSubstitution() {
      const data = {
        team_id: props.teamId,
        player_in_id: subForm.value.player_in_id,
        player_out_id: subForm.value.player_out_id,
        match_minute: subForm.value.match_minute,
      };
      if (subForm.value.extra_time) {
        data.extra_time = subForm.value.extra_time;
      }
      emit('add-substitution', data);
      subForm.value = {
        player_in_id: '',
        player_out_id: '',
        match_minute: null,
        extra_time: null,
      };
    }

    function submitCard() {
      const data = {
        team_id: props.teamId,
        card_type: cardForm.value.card_type,
        match_minute: cardForm.value.match_minute,
      };
      if (cardForm.value.player_id) {
        data.player_id = cardForm.value.player_id;
      } else {
        data.player_name = cardForm.value.player_name.trim();
      }
      if (cardForm.value.extra_time) {
        data.extra_time = cardForm.value.extra_time;
      }
      emit('add-card', data);
      cardForm.value = {
        player_id: '',
        player_name: '',
        card_type: 'yellow_card',
        match_minute: null,
        extra_time: null,
      };
    }

    function onStartedChanged(player) {
      if (player.started) {
        player.played = true;
      }
    }

    function submitStats() {
      const entries = editableStats.value.map(s => ({
        player_id: s.player_id,
        started: s.started,
        played: s.played || s.started,
        minutes_played: s.minutes_played,
        yellow_cards: s.yellow_cards || 0,
        red_cards: s.red_card ? 1 : 0,
      }));
      emit('save-stats', props.teamId, entries);
    }

    return {
      goalForm,
      subForm,
      cardForm,
      editableStats,
      goalEvents,
      subEvents,
      cardEvents,
      canSubmitGoal,
      canSubmitCard,
      assistRosterOptions,
      canPickAssist,
      formatMinute,
      playerDisplayName,
      onStartedChanged,
      submitGoal,
      submitSubstitution,
      submitCard,
      submitStats,
    };
  },
};
</script>
