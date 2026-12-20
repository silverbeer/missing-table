<template>
  <div class="space-y-5">
    <p
      v-if="error"
      role="alert"
      class="rounded-lg bg-danger-panel px-3 py-2 text-sm text-on-danger-panel"
    >
      {{ error }}
    </p>

    <p
      v-if="!canEdit"
      class="rounded-lg bg-surface-alt px-3 py-2 text-center text-xs text-fg-muted"
    >
      View only - you can only edit stats for your own team.
    </p>

    <section>
      <h4 class="mb-2 text-sm font-semibold text-fg">Goals</h4>
      <EventList
        v-slot="{ event }"
        :events="goalEvents"
        empty="No goals recorded."
        :can-edit="canEdit"
        @remove="$emit('remove-goal', $event)"
        >{{ event.player_name || 'Unknown' }}</EventList
      >
      <div v-if="canEdit" class="flex flex-wrap items-end gap-2">
        <PlayerField
          v-model="goalForm.player_id"
          v-model:name="goalForm.player_name"
          label="Player"
          :players="roster"
          free-text
        />
        <PlayerField
          v-if="canPickAssist"
          v-model="goalForm.assist_player_id"
          label="Assist"
          none="No assist"
          :players="assistRosterOptions"
        />
        <MinuteFields
          v-model:minute="goalForm.match_minute"
          v-model:extra="goalForm.extra_time"
        />
        <AppButton
          :disabled="!canSubmitGoal || !goalForm.match_minute"
          aria-label="Add goal"
          @click="submitGoal"
          >Add</AppButton
        >
      </div>
    </section>

    <section>
      <h4 class="mb-2 text-sm font-semibold text-fg">Substitutions</h4>
      <EventList
        v-slot="{ event }"
        :events="subEvents"
        empty="No substitutions recorded."
        :can-edit="canEdit"
        @remove="$emit('remove-substitution', $event)"
        >{{ event.message }}</EventList
      >
      <div v-if="canEdit" class="flex flex-wrap items-end gap-2">
        <PlayerField
          v-model="subForm.player_in_id"
          label="Player On"
          :players="roster"
        />
        <PlayerField
          v-model="subForm.player_out_id"
          label="Player Off"
          :players="roster"
        />
        <MinuteFields
          v-model:minute="subForm.match_minute"
          v-model:extra="subForm.extra_time"
        />
        <AppButton
          :disabled="
            !subForm.player_in_id ||
            !subForm.player_out_id ||
            !subForm.match_minute
          "
          aria-label="Add substitution"
          @click="submitSubstitution"
          >Add</AppButton
        >
      </div>
    </section>

    <section>
      <h4 class="mb-2 text-sm font-semibold text-fg">Cards</h4>
      <EventList
        v-slot="{ event }"
        :events="cardEvents"
        empty="No cards recorded."
        :can-edit="canEdit"
        @remove="$emit('remove-card', $event)"
      >
        <CardIcon :kind="event.event_type === 'red_card' ? 'red' : 'yellow'" />
        {{ event.player_name || 'Unknown' }}
      </EventList>
      <div v-if="canEdit" class="flex flex-wrap items-end gap-2">
        <PlayerField
          v-model="cardForm.player_id"
          v-model:name="cardForm.player_name"
          label="Player"
          :players="roster"
          free-text
        />
        <div class="w-28">
          <label :for="cardTypeId" class="mb-1 block text-xs text-fg-muted"
            >Card</label
          >
          <AppSelect
            :id="cardTypeId"
            v-model="cardForm.card_type"
            class="w-full"
          >
            <option value="yellow_card">Yellow</option>
            <option value="red_card">Red</option>
          </AppSelect>
        </div>
        <MinuteFields
          v-model:minute="cardForm.match_minute"
          v-model:extra="cardForm.extra_time"
        />
        <AppButton
          :disabled="!canSubmitCard || !cardForm.match_minute"
          aria-label="Add card"
          @click="submitCard"
          >Add</AppButton
        >
      </div>
    </section>

    <section>
      <h4 class="mb-2 text-sm font-semibold text-fg">Player Stats</h4>

      <div v-if="playerStats.length" class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="text-fg-muted text-xs border-b border-line">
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
              class="border-b border-line"
            >
              <td class="py-1.5 px-2 text-fg-muted">
                {{ player.jersey_number }}
              </td>
              <td class="py-1.5 px-2 text-fg">
                {{ playerDisplayName(player) }}
              </td>
              <td class="text-center py-1.5 px-2">
                <input
                  v-if="canEdit"
                  type="checkbox"
                  v-model="player.started"
                  @change="onStartedChanged(player)"
                  class="rounded-sm bg-card border-line text-brand-500"
                />
                <span v-else class="text-fg-muted">{{
                  player.started ? 'Y' : '-'
                }}</span>
              </td>
              <td class="text-center py-1.5 px-2">
                <input
                  v-if="canEdit"
                  type="checkbox"
                  v-model="player.played"
                  :disabled="player.started"
                  class="rounded-sm bg-card border-line text-brand-500 disabled:opacity-50"
                />
                <span v-else class="text-fg-muted">{{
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
                  class="w-14 bg-card text-fg text-sm text-center rounded-sm px-1 py-0.5 border border-line"
                />
                <span v-else class="text-fg-muted">{{
                  player.minutes_played
                }}</span>
              </td>
              <td class="text-center py-1.5 px-2 text-fg-muted">
                {{ player.goals }}
              </td>
              <td class="text-center py-1.5 px-2">
                <input
                  v-if="canEdit"
                  type="number"
                  v-model.number="player.yellow_cards"
                  min="0"
                  max="2"
                  class="w-10 bg-card text-fg text-sm text-center rounded-sm px-1 py-0.5 border border-line"
                />
                <span v-else class="text-fg-muted">{{
                  player.yellow_cards || 0
                }}</span>
              </td>
              <td class="text-center py-1.5 px-2">
                <input
                  v-if="canEdit"
                  type="checkbox"
                  v-model="player.red_card"
                  class="rounded-sm bg-card border-line text-brand-500"
                />
                <span v-else class="text-fg-muted">{{
                  player.red_card ? 'Y' : '-'
                }}</span>
              </td>
            </tr>
          </tbody>
        </table>

        <div v-if="canEdit" class="mt-3 flex justify-end">
          <AppButton variant="primary" :disabled="saving" @click="submitStats">
            {{ saving ? 'Saving...' : 'Save Player Stats' }}
          </AppButton>
        </div>
      </div>
      <div v-else class="text-fg-muted text-xs">
        No squad players found for this team.
      </div>
    </section>
  </div>
</template>

<script>
import { ref, computed, useId, watch } from 'vue';
import CardIcon from '../match/CardIcon.vue';
import AppButton from '../ui/AppButton.vue';
import AppSelect from '../ui/AppSelect.vue';
import EventList from './EventList.vue';
import MinuteFields from './MinuteFields.vue';
import PlayerField from './PlayerField.vue';

export default {
  name: 'TeamStatsPanel',
  components: {
    AppButton,
    AppSelect,
    CardIcon,
    EventList,
    MinuteFields,
    PlayerField,
  },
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
    const cardTypeId = useId();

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
      cardTypeId,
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
