<template>
  <div class="admin-controls">
    <!-- Lineup Section (collapsible) -->
    <div class="lineup-section">
      <button
        @click="toggleLineupSection"
        class="section-toggle"
        :class="{ expanded: showLineupSection }"
      >
        <span class="toggle-icon">{{ showLineupSection ? '-' : '+' }}</span>
        Lineup
      </button>

      <div v-if="showLineupSection" class="lineup-content">
        <!-- Team tabs -->
        <div class="team-tabs">
          <button
            @click="activeLineupTab = 'home'"
            :class="['tab-button', { active: activeLineupTab === 'home' }]"
          >
            {{ matchState.home_team_name }}
          </button>
          <button
            @click="activeLineupTab = 'away'"
            :class="['tab-button', { active: activeLineupTab === 'away' }]"
          >
            {{ matchState.away_team_name }}
          </button>
        </div>

        <!-- Lineup manager for selected team -->
        <div v-if="lineupsLoading" class="lineup-loading">
          Loading lineups...
        </div>
        <div v-else-if="lineupLoadError" class="lineup-error">
          <p>{{ lineupLoadError }}</p>
          <button @click="loadLineupsAndRosters" class="retry-button">
            Retry
          </button>
        </div>
        <!-- After kickoff the saved lineup is the kickoff XI: subs and
             position changes are events (SB-2119). It can still be corrected,
             with the same warning as Android's Starting XI tab. A team with
             no lineup saved can still set one. -->
        <div
          v-else-if="lineupLocked"
          class="kickoff-xi"
          data-testid="kickoff-xi"
        >
          <p class="kickoff-note">
            Kick-off XI — use Subs for changes during the match
          </p>
          <button
            type="button"
            class="edit-kickoff-button"
            data-testid="edit-kickoff-xi"
            @click="editKickoffXi = true"
          >
            Edit kick-off XI
          </button>
          <FormationField
            :formation="activeLineup.formation_name"
            :assignments="kickoffAssignments"
            :roster="activeRoster"
            :sport-type="sportType"
            readonly
          />
        </div>
        <template v-else>
          <p
            v-if="
              matchState.kickoff_time &&
              (activeLineup?.positions || []).length > 0
            "
            class="kickoff-warning"
            data-testid="kickoff-warning"
          >
            Changes here rewrite the kick-off lineup. For a sub, use Subs.
          </p>
          <LineupManager
            v-if="activeLineupTab === 'home'"
            class="dark"
            :team-id="matchState.home_team_id"
            :team-name="matchState.home_team_name"
            :age-group-name="matchState.age_group_name"
            :roster="homeRoster"
            :initial-lineup="homeLineup"
            :saving="savingLineup"
            :sport-type="sportType"
            @save="handleSaveLineup(matchState.home_team_id, $event)"
          />
          <LineupManager
            v-else
            class="dark"
            :team-id="matchState.away_team_id"
            :team-name="matchState.away_team_name"
            :age-group-name="matchState.age_group_name"
            :roster="awayRoster"
            :initial-lineup="awayLineup"
            :saving="savingLineup"
            :sport-type="sportType"
            @save="handleSaveLineup(matchState.away_team_id, $event)"
          />
        </template>
      </div>
    </div>

    <!-- Half-time break countdown (SB-1353) -->
    <div
      v-if="matchPeriod === 'Halftime' && breakRemaining !== null"
      :class="['halftime-countdown', { overdue: breakOverdue }]"
      data-testid="halftime-countdown"
    >
      <template v-if="breakOverdue">
        2nd half overdue &middot; {{ breakCountdown }}
      </template>
      <template v-else>Half time &middot; {{ breakCountdown }} left</template>
    </div>

    <!-- Clock Controls -->
    <div class="clock-controls">
      <button
        v-if="matchPeriod === 'Not Started'"
        @click="showStartModal = true"
        class="control-button start"
      >
        Start Match
      </button>

      <button
        v-if="matchPeriod === '1st Half'"
        @click="clickHalftime"
        class="control-button halftime"
      >
        Half-time
      </button>

      <button
        v-if="matchPeriod === 'Halftime'"
        @click="clickStartSecondHalf"
        :class="['control-button', breakOverdue ? 'overdue' : 'start']"
        data-testid="start-second-half"
      >
        Start 2nd Half
      </button>

      <button
        v-if="matchPeriod === 'Halftime'"
        @click="showCancelHalftimeModal = true"
        class="control-button rewind"
        title="Roll back to first half if half-time was clicked by mistake"
      >
        Back to 1st Half
      </button>

      <button
        v-if="matchPeriod === '2nd Half'"
        @click="showEndMatchModal = true"
        class="control-button end"
        data-testid="end-match"
      >
        End Match
      </button>

      <button
        v-if="matchPeriod === 'Full Time'"
        @click="showReopenModal = true"
        class="control-button reopen"
      >
        Reopen Match
      </button>
    </div>

    <!-- Who is missing from the stats (SB-2204) -->
    <MatchChecks
      v-if="matchPeriod === 'Full Time' && matchState.match_id"
      :match-id="matchState.match_id"
      fix-label="Correct match stats"
      @fix="emit('open-stats')"
    />

    <!-- Goal & Card Buttons - only when clock is running (1st or 2nd half);
         Subs and Switch at halftime too (SB-2119, SB-2208) -->
    <div
      v-if="
        matchPeriod === '1st Half' ||
        matchPeriod === '2nd Half' ||
        matchPeriod === 'Halftime'
      "
      class="goal-controls"
    >
      <template v-if="matchPeriod !== 'Halftime'">
        <button @click="showGoalModal = true" class="control-button goal">
          + Goal
        </button>
        <button @click="showCardModal = true" class="control-button card">
          + Card
        </button>
      </template>
      <button
        @click="openSubs('subs')"
        class="control-button subs"
        data-testid="open-subs"
      >
        Subs
      </button>
      <button
        @click="openSubs('switch')"
        class="control-button switch"
        data-testid="open-switch"
        title="Two players switch positions; nobody goes off"
      >
        Switch
      </button>
    </div>

    <!-- Penalty shootout (SB-2127) -->
    <ShootoutPanel
      v-if="matchPeriod === 'Penalties' && postPenaltyKick"
      :match-state="matchState"
      :kicks="shootoutKicks"
      :home-roster="homeRoster"
      :away-roster="awayRoster"
      :post-penalty-kick="postPenaltyKick"
      :undo-last-penalty-kick="undoLastPenaltyKick"
      @end-match="showEndMatchModal = true"
      @cancel-shootout="emit('update-clock', 'cancel_shootout')"
    />

    <SubsPanel
      v-if="showSubsPanel"
      :mode="subsMode"
      :teams="subTeams"
      :loading="lineupsLoading"
      :load-error="lineupLoadError"
      :post-substitution="postSubstitution"
      :post-position-change="postPositionChange"
      @close="showSubsPanel = false"
      @done="showSubsPanel = false"
    />

    <!-- Sent off this match (SB-2118): off for good, his team plays short. -->
    <p
      v-if="sentOffPlayers.length"
      class="sent-off-line"
      data-testid="sent-off"
    >
      🟥 Sent off: {{ sentOffPlayers.map(formatPlayerOption).join(', ') }}
    </p>

    <!-- Goal Modal -->
    <div
      v-if="showGoalModal"
      class="modal-overlay"
      @click.self="closeGoalModal"
    >
      <div class="modal-content">
        <h3 class="modal-title">Record Goal</h3>

        <div class="form-group">
          <label>Team</label>
          <div class="team-selector">
            <button
              @click="selectTeam(matchState.home_team_id)"
              :class="[
                'team-button',
                { selected: goalTeamId === matchState.home_team_id },
              ]"
            >
              {{ matchState.home_team_name }}
            </button>
            <button
              @click="selectTeam(matchState.away_team_id)"
              :class="[
                'team-button',
                { selected: goalTeamId === matchState.away_team_id },
              ]"
            >
              {{ matchState.away_team_name }}
            </button>
          </div>
        </div>

        <div class="form-group">
          <label for="player-select">Goal Scorer</label>
          <div v-if="rostersLoading" class="roster-loading">
            Loading squad...
          </div>
          <select
            v-else-if="currentTeamRoster.length > 0"
            id="player-select"
            v-model="selectedPlayerId"
            class="player-select"
          >
            <option :value="null">Select player...</option>
            <option
              v-for="player in currentTeamRoster"
              :key="player.id"
              :value="player.id"
            >
              {{ formatPlayerOption(player) }}
            </option>
            <option value="other">Other (type name)</option>
          </select>
          <div v-else class="no-roster-message">No squad available</div>
          <!-- Fallback text input when "Other" is selected or no roster -->
          <input
            v-if="
              selectedPlayerId === 'other' || currentTeamRoster.length === 0
            "
            v-model="goalPlayerName"
            type="text"
            placeholder="Enter player name"
            class="text-input mt-2"
          />
        </div>

        <div v-if="canPickAssist" class="form-group">
          <label for="assist-select">Assist (optional)</label>
          <select
            id="assist-select"
            v-model="selectedAssistPlayerId"
            class="player-select"
          >
            <option :value="null">No assist</option>
            <option
              v-for="player in assistRosterOptions"
              :key="player.id"
              :value="player.id"
            >
              {{ formatPlayerOption(player) }}
            </option>
          </select>
        </div>

        <div class="form-group">
          <label for="goal-message">Description (optional)</label>
          <input
            id="goal-message"
            v-model="goalMessage"
            type="text"
            placeholder="e.g., Header from corner"
            class="text-input"
          />
        </div>

        <div class="modal-actions">
          <button @click="closeGoalModal" class="cancel-button">Cancel</button>
          <button
            @click="submitGoal"
            :disabled="!canSubmitGoal"
            class="submit-button"
          >
            Record Goal
          </button>
        </div>
      </div>
    </div>

    <!-- Start Match Modal -->
    <div
      v-if="showStartModal"
      class="modal-overlay"
      @click.self="showStartModal = false"
    >
      <div class="modal-content">
        <h3 class="modal-title">Start Match</h3>

        <!-- Warns, never blocks (SB-2204) -->
        <MatchChecks
          v-if="matchState.match_id"
          :match-id="matchState.match_id"
          @loaded="startWarnings = $event.length"
        />

        <div class="form-group">
          <label>Half Duration (minutes)</label>
          <div class="duration-presets">
            <button
              @click="selectedDuration = 35"
              :class="['preset-button', { selected: selectedDuration === 35 }]"
            >
              35 (U13)
            </button>
            <button
              @click="selectedDuration = 40"
              :class="['preset-button', { selected: selectedDuration === 40 }]"
            >
              40 (U14)
            </button>
            <button
              @click="selectedDuration = 45"
              :class="['preset-button', { selected: selectedDuration === 45 }]"
            >
              45 (U15+)
            </button>
          </div>
          <div class="duration-input-row">
            <input
              v-model.number="selectedDuration"
              type="number"
              min="20"
              max="60"
              class="duration-input"
            />
            <span class="duration-label"
              >min/half = {{ selectedDuration * 2 }} min total</span
            >
          </div>
        </div>

        <div class="modal-actions">
          <button @click="showStartModal = false" class="cancel-button">
            Cancel
          </button>
          <button
            @click="startMatch"
            :disabled="selectedDuration < 20 || selectedDuration > 60"
            class="submit-button"
            data-testid="confirm-start-match"
          >
            {{ startWarnings ? 'Start anyway' : 'Start Match' }}
          </button>
        </div>
      </div>
    </div>
    <!-- Card Modal -->
    <div
      v-if="showCardModal"
      class="modal-overlay"
      @click.self="closeCardModal"
    >
      <div class="modal-content">
        <h3 class="modal-title">Record Card</h3>

        <div class="form-group">
          <label>Team</label>
          <div class="team-selector">
            <button
              @click="selectCardTeam(matchState.home_team_id)"
              :class="[
                'team-button',
                { selected: cardTeamId === matchState.home_team_id },
              ]"
            >
              {{ matchState.home_team_name }}
            </button>
            <button
              @click="selectCardTeam(matchState.away_team_id)"
              :class="[
                'team-button',
                { selected: cardTeamId === matchState.away_team_id },
              ]"
            >
              {{ matchState.away_team_name }}
            </button>
          </div>
        </div>

        <div class="form-group">
          <label>Card Type</label>
          <div class="team-selector">
            <button
              @click="selectedCardType = 'yellow_card'"
              :class="[
                'team-button card-yellow',
                { selected: selectedCardType === 'yellow_card' },
              ]"
            >
              Yellow
            </button>
            <button
              @click="selectedCardType = 'red_card'"
              :class="[
                'team-button card-red',
                { selected: selectedCardType === 'red_card' },
              ]"
            >
              Red
            </button>
          </div>
        </div>

        <div class="form-group">
          <label for="card-player-select">Player</label>
          <div v-if="rostersLoading" class="roster-loading">
            Loading squad...
          </div>
          <select
            v-else-if="cardTeamRoster.length > 0"
            id="card-player-select"
            v-model="cardPlayerId"
            class="player-select"
          >
            <option :value="null">Select player...</option>
            <option
              v-for="player in cardTeamRoster"
              :key="player.id"
              :value="player.id"
            >
              {{ formatPlayerOption(player) }}
            </option>
            <option value="other">Other (type name)</option>
          </select>
          <div v-else class="no-roster-message">No squad available</div>
          <!-- Fallback text input when "Other" is selected or no roster -->
          <input
            v-if="cardPlayerId === 'other' || cardTeamRoster.length === 0"
            v-model="cardPlayerName"
            type="text"
            placeholder="Enter player name or number"
            class="text-input mt-2"
          />
          <p
            v-if="secondYellowWarning"
            class="second-yellow-warning"
            data-testid="second-yellow-warning"
          >
            {{ secondYellowWarning }}
          </p>
        </div>

        <div class="form-group">
          <label for="card-message">Reason (optional)</label>
          <input
            id="card-message"
            v-model="cardMessage"
            type="text"
            placeholder="e.g., Dangerous tackle"
            class="text-input"
          />
        </div>

        <div class="modal-actions">
          <button @click="closeCardModal" class="cancel-button">Cancel</button>
          <button
            @click="submitCard"
            :disabled="!canSubmitCard"
            class="submit-button"
            :class="
              selectedCardType === 'red_card' ? 'submit-red' : 'submit-yellow'
            "
          >
            Record Card
          </button>
        </div>
      </div>
    </div>

    <!-- End Match Confirmation Modal -->
    <div
      v-if="showEndMatchModal"
      class="modal-overlay"
      @click.self="showEndMatchModal = false"
    >
      <div class="modal-content" data-testid="end-match-modal">
        <h3 class="modal-title">
          {{ offerPens ? 'Level at full-time' : 'End Match?' }}
        </h3>
        <p class="confirm-text">
          Final score:
          <strong>
            {{ matchState.home_team_name }} {{ matchState.home_score ?? 0 }} -
            {{ matchState.away_score ?? 0 }} {{ matchState.away_team_name }}
          </strong>
          <template v-if="matchPeriod === 'Penalties'">
            <br />
            Penalties:
            <strong data-testid="end-match-pens">
              {{ matchState.home_penalty_score ?? 0 }} -
              {{ matchState.away_penalty_score ?? 0 }}
            </strong>
          </template>
        </p>
        <p v-if="offerPens" class="confirm-subtext">
          Going to penalties? Record each kick, then end the match. Or end it
          now as a draw.
        </p>
        <p v-else class="confirm-subtext">
          The match will be marked complete. If you ended it by mistake you can
          reopen it afterwards.
        </p>
        <div v-if="offerPens" class="best-of" data-testid="best-of">
          <span class="best-of-label">Kicks each before sudden death</span>
          <div class="best-of-stepper">
            <button
              type="button"
              class="stepper-button"
              aria-label="Fewer kicks"
              :disabled="shootoutBestOf <= 1"
              data-testid="best-of-down"
              @click="shootoutBestOf--"
            >
              &minus;
            </button>
            <span class="best-of-value" data-testid="best-of-value">
              Best of {{ shootoutBestOf }}
            </span>
            <button
              type="button"
              class="stepper-button"
              aria-label="More kicks"
              :disabled="shootoutBestOf >= 10"
              data-testid="best-of-up"
              @click="shootoutBestOf++"
            >
              +
            </button>
          </div>
        </div>
        <div :class="['modal-actions', { stacked: offerPens }]">
          <button
            v-if="offerPens"
            @click="confirmGoToPens"
            class="submit-button submit-yellow"
            data-testid="go-to-pens"
          >
            Go to Pens
          </button>
          <button
            @click="confirmEndMatch"
            class="submit-button submit-red"
            data-testid="confirm-end-match"
          >
            {{ offerPens ? 'End as a draw' : 'End Match' }}
          </button>
          <button @click="showEndMatchModal = false" class="cancel-button">
            Cancel
          </button>
        </div>
      </div>
    </div>

    <!-- Halftime Early-Click Warning Modal -->
    <div
      v-if="showHalftimeConfirmModal"
      class="modal-overlay"
      @click.self="showHalftimeConfirmModal = false"
    >
      <div class="modal-content">
        <h3 class="modal-title">Half-time already?</h3>
        <p class="confirm-text">
          Only <strong>{{ formatClock(firstHalfElapsedSeconds) }}</strong> has
          been played. Each half is set to
          <strong>{{ matchState.half_duration ?? 45 }}:00</strong>.
        </p>
        <p class="confirm-subtext">
          If this was a mistake, hit Cancel and keep playing — the clock keeps
          running.
        </p>
        <div class="modal-actions">
          <button
            @click="showHalftimeConfirmModal = false"
            class="cancel-button"
          >
            Cancel
          </button>
          <button @click="confirmHalftime" class="submit-button submit-yellow">
            Yes, start halftime
          </button>
        </div>
      </div>
    </div>

    <!-- Cancel Halftime (Back to First Half) Confirmation Modal -->
    <div
      v-if="showCancelHalftimeModal"
      class="modal-overlay"
      @click.self="showCancelHalftimeModal = false"
    >
      <div class="modal-content">
        <h3 class="modal-title">Back to first half?</h3>
        <p class="confirm-text">
          The match clock will resume at
          <strong>{{ formatClock(projectedResumeSeconds) }}</strong> match time
          (counted from kick-off).
        </p>
        <p class="confirm-subtext">
          Use this if half-time was clicked by mistake. Goals and cards are
          unaffected.
        </p>
        <div class="modal-actions">
          <button
            @click="showCancelHalftimeModal = false"
            class="cancel-button"
          >
            Cancel
          </button>
          <button @click="confirmCancelHalftime" class="submit-button">
            Yes, roll back
          </button>
        </div>
      </div>
    </div>

    <!-- Backdated 2nd-half start (SB-1353) -->
    <div
      v-if="showSecondHalfModal"
      class="modal-overlay"
      @click.self="showSecondHalfModal = false"
      data-testid="second-half-modal"
    >
      <div class="modal-content">
        <h3 class="modal-title">Start the 2nd half</h3>
        <p class="confirm-text">
          The {{ BREAK_MINUTES }}-minute break ended at
          <strong>{{ breakEndLabel }}</strong> &mdash; when did the 2nd half
          kick off?
        </p>
        <div class="modal-actions stacked">
          <button
            @click="startSecondHalfAtBreakEnd"
            class="submit-button"
            data-testid="second-half-at-break-end"
          >
            At {{ breakEndLabel }} (end of break)
          </button>
          <button
            @click="startSecondHalfNow"
            class="submit-button submit-secondary"
            data-testid="second-half-now"
          >
            Just now
          </button>
          <button @click="showSecondHalfModal = false" class="cancel-button">
            Cancel
          </button>
        </div>
      </div>
    </div>

    <!-- Reopen Match Confirmation Modal -->
    <div
      v-if="showReopenModal"
      class="modal-overlay"
      @click.self="showReopenModal = false"
    >
      <div class="modal-content">
        <h3 class="modal-title">Reopen Match?</h3>
        <p class="confirm-text">
          The match will return to the 2nd Half so you can keep scoring. The
          existing score and events are preserved.
        </p>
        <div class="modal-actions">
          <button @click="showReopenModal = false" class="cancel-button">
            Cancel
          </button>
          <button @click="confirmReopen" class="submit-button">
            Reopen Match
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onUnmounted } from 'vue';
import LineupManager from './LineupManager.vue';
import FormationField from './FormationField.vue';
import MatchChecks from './MatchChecks.vue';
import SubsPanel from './SubsPanel.vue';
import ShootoutPanel from './ShootoutPanel.vue';
import { getFormations } from '../../config/formations';
import {
  assistCandidates,
  changesOf,
  pitchTimeline,
  replay,
  sentOff,
  startingPitch,
  toPitchEvent,
} from '@/utils/onPitch';
import {
  eligibilityQuestion,
  flaggedInLineup,
  isSecondYellow,
  sentOffIds,
  withoutSentOff,
} from '@/utils/sendingOff';
import {
  BREAK_MINUTES,
  remainingSeconds,
  countdownText,
  isOverdue,
  expectedSecondHalfStart,
  shouldOfferBackdate,
} from '@/utils/halftimeBreak';

const props = defineProps({
  matchState: {
    type: Object,
    required: true,
  },
  matchPeriod: {
    type: String,
    required: true,
  },
  fetchRosters: {
    type: Function,
    default: null,
  },
  fetchLineups: {
    type: Function,
    default: null,
  },
  saveLineup: {
    type: Function,
    default: null,
  },
  homeLineup: {
    type: Object,
    default: null,
  },
  awayLineup: {
    type: Object,
    default: null,
  },
  sportType: {
    type: String,
    default: 'soccer',
  },
  // The match timeline: who has been sent off (SB-2118).
  events: {
    type: Array,
    default: () => [],
  },
  // (teamId) => {previous_match, players} | null (SB-2116).
  fetchSuspensionRisk: {
    type: Function,
    default: null,
  },
  // Every sub, position change and card, oldest first; null when the
  // backend sent none and `events` stands in (SB-2119).
  pitchEvents: {
    type: Array,
    default: null,
  },
  // (teamId, playerOutId, playerInId) => {success, error} (SB-2119).
  postSubstitution: {
    type: Function,
    default: null,
  },
  // (teamId, playerId, position) => {success, error} (SB-2119).
  postPositionChange: {
    type: Function,
    default: null,
  },
  // Every penalty shootout kick, oldest first (SB-2127).
  shootoutKicks: {
    type: Array,
    default: () => [],
  },
  // (teamId, scored, playerId) => {success, error} (SB-2127).
  postPenaltyKick: {
    type: Function,
    default: null,
  },
  // () => {success, error} (SB-2127).
  undoLastPenaltyKick: {
    type: Function,
    default: null,
  },
});

const emit = defineEmits([
  'update-clock',
  'post-goal',
  'post-card',
  'reopen-match',
  'open-stats',
]);

// Goal modal state
const showGoalModal = ref(false);
const goalTeamId = ref(null);
const goalPlayerName = ref('');
const goalMessage = ref('');
const selectedPlayerId = ref(null);
const selectedAssistPlayerId = ref(null);

// Roster state
const homeRoster = ref([]);
const awayRoster = ref([]);
const rostersLoading = ref(false);
const rostersLoaded = ref(false);

// Card modal state
const showCardModal = ref(false);
const cardTeamId = ref(null);
const cardPlayerId = ref(null);
const cardPlayerName = ref('');
const selectedCardType = ref('yellow_card');
const cardMessage = ref('');

// Start match modal state
const showStartModal = ref(false);
const startWarnings = ref(0);

// End match / reopen confirmation modal state
const showEndMatchModal = ref(false);
const showReopenModal = ref(false);

// Halftime guard + rollback modal state
const EARLY_HALFTIME_GRACE_SECONDS = 120;
const showHalftimeConfirmModal = ref(false);
const showCancelHalftimeModal = ref(false);
const firstHalfElapsedSeconds = ref(0);
const projectedResumeSeconds = ref(0);

function computeFirstHalfElapsed() {
  if (!props.matchState?.kickoff_time) return 0;
  const elapsedMs =
    Date.now() - new Date(props.matchState.kickoff_time).getTime();
  return Math.max(0, elapsedMs / 1000);
}

function formatClock(seconds) {
  const total = Math.max(0, Math.floor(seconds));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function clickHalftime() {
  const elapsed = computeFirstHalfElapsed();
  const halfDurationSeconds = (props.matchState?.half_duration ?? 45) * 60;
  if (elapsed < halfDurationSeconds - EARLY_HALFTIME_GRACE_SECONDS) {
    firstHalfElapsedSeconds.value = elapsed;
    showHalftimeConfirmModal.value = true;
    return;
  }
  emit('update-clock', 'start_halftime');
}

function confirmHalftime() {
  showHalftimeConfirmModal.value = false;
  emit('update-clock', 'start_halftime');
}

function confirmCancelHalftime() {
  showCancelHalftimeModal.value = false;
  emit('update-clock', 'cancel_halftime');
}

watch(showCancelHalftimeModal, newVal => {
  if (newVal) {
    projectedResumeSeconds.value = computeFirstHalfElapsed();
  }
});

// Half-time break countdown + backdated 2nd-half start (SB-1353)
const now = ref(Date.now());
let breakTimer = null;

function stopBreakTimer() {
  if (breakTimer) {
    clearInterval(breakTimer);
    breakTimer = null;
  }
}

watch(
  () => props.matchPeriod,
  period => {
    stopBreakTimer();
    if (period === 'Halftime') {
      now.value = Date.now();
      breakTimer = setInterval(() => {
        now.value = Date.now();
      }, 1000);
    }
  },
  { immediate: true }
);

onUnmounted(stopBreakTimer);

const breakRemaining = computed(() =>
  remainingSeconds(props.matchState?.halftime_start, now.value)
);
const breakOverdue = computed(() => isOverdue(breakRemaining.value));
const breakCountdown = computed(() => countdownText(breakRemaining.value));

const showSecondHalfModal = ref(false);
const secondHalfBackdate = ref(null);
const breakEndLabel = computed(() =>
  secondHalfBackdate.value
    ? secondHalfBackdate.value.toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
      })
    : ''
);

function clickStartSecondHalf() {
  const halftimeStart = props.matchState?.halftime_start;
  const nowMs = Date.now();
  if (shouldOfferBackdate(halftimeStart, nowMs)) {
    secondHalfBackdate.value = expectedSecondHalfStart(halftimeStart, nowMs);
    showSecondHalfModal.value = true;
    return;
  }
  emit('update-clock', 'start_second_half');
}

function startSecondHalfAtBreakEnd() {
  showSecondHalfModal.value = false;
  emit('update-clock', {
    action: 'start_second_half',
    occurred_at: secondHalfBackdate.value.toISOString(),
  });
}

function startSecondHalfNow() {
  showSecondHalfModal.value = false;
  emit('update-clock', 'start_second_half');
}

function confirmEndMatch() {
  showEndMatchModal.value = false;
  emit('update-clock', 'end_match');
}

// A level match whose competition settles draws on penalties (Flex, Fest, a
// knockout) is offered pens at full time (SB-2127). League play never is.
const offerPens = computed(
  () =>
    props.matchPeriod === '2nd Half' &&
    !!props.matchState?.shootout_eligible &&
    (props.matchState?.home_score ?? 0) === (props.matchState?.away_score ?? 0)
);

// Kicks per side before sudden death: varies by age group (Fest ran best
// of 3 at U15, best of 5 at U16), so the scorer sets it at the pitch.
const shootoutBestOf = ref(5);

function confirmGoToPens() {
  showEndMatchModal.value = false;
  emit('update-clock', {
    action: 'start_shootout',
    best_of: shootoutBestOf.value,
  });
}

// The kicker picker needs the rosters; load them once pens begin.
watch(
  () => props.matchPeriod,
  async period => {
    if (period !== 'Penalties' || !props.fetchRosters || rostersLoaded.value)
      return;
    rostersLoading.value = true;
    try {
      const rosters = await props.fetchRosters();
      homeRoster.value = rosters.home || [];
      awayRoster.value = rosters.away || [];
      rostersLoaded.value = true;
    } catch (err) {
      console.error('Failed to load rosters:', err);
    } finally {
      rostersLoading.value = false;
    }
  },
  { immediate: true }
);

function confirmReopen() {
  showReopenModal.value = false;
  emit('reopen-match');
}

// Lineup section state
const showLineupSection = ref(false);
const activeLineupTab = ref('home');
const lineupsLoading = ref(false);
const lineupsLoaded = ref(false);
const lineupLoadError = ref(null);
const savingLineup = ref(false);

// Toggle lineup section
function toggleLineupSection() {
  showLineupSection.value = !showLineupSection.value;

  // Load rosters and lineups when section is opened for the first time
  if (showLineupSection.value && !lineupsLoaded.value) {
    loadLineupsAndRosters();
  }
}

// Load lineups and rosters
async function loadLineupsAndRosters() {
  lineupsLoading.value = true;
  lineupLoadError.value = null;
  try {
    // Load rosters if not already loaded
    if (props.fetchRosters && !rostersLoaded.value) {
      const rosters = await props.fetchRosters();
      homeRoster.value = rosters.home || [];
      awayRoster.value = rosters.away || [];
      rostersLoaded.value = true;
    }

    // Load lineups
    if (props.fetchLineups) {
      await props.fetchLineups();
    }

    lineupsLoaded.value = true;
  } catch (err) {
    // SB-118: leave lineupsLoaded false and surface the error so the user
    // can retry — previously a failed load looked like an empty lineup.
    console.error('Failed to load lineups and rosters:', err);
    lineupLoadError.value =
      'Could not load lineups. Check your connection and retry.';
  } finally {
    lineupsLoading.value = false;
  }
}

// After kickoff the saved lineup is the kickoff XI and is shown read-only:
// saving it would rewrite who started (SB-2119). Subs are events. A team
// with no lineup yet can still set one — without it there is nothing to
// sub against.
const activeLineup = computed(() =>
  activeLineupTab.value === 'home' ? props.homeLineup : props.awayLineup
);
const activeRoster = computed(() =>
  activeLineupTab.value === 'home' ? homeRoster.value : awayRoster.value
);
// Android's Starting XI tab stays editable after kickoff with a warning;
// here the kickoff XI shows first and "Edit kickoff XI" opens the editor.
const editKickoffXi = ref(false);
const lineupLocked = computed(
  () =>
    !editKickoffXi.value &&
    !!props.matchState.kickoff_time &&
    (activeLineup.value?.positions || []).length > 0
);
const kickoffAssignments = computed(() =>
  (activeLineup.value?.positions || []).map(p => {
    const player = activeRoster.value.find(r => r.id === p.player_id);
    return {
      player_id: p.player_id,
      position: p.position,
      jersey_number: p.jersey_number || player?.jersey_number,
      display_name: p.display_name || player?.display_name || '',
    };
  })
);

// ── Live subs and position changes (SB-2119) ──
// Who is on the pitch now: the kickoff XI with the match's subs, moves and
// sendings-off replayed oldest-first, exactly as the Android scorer does.
const showSubsPanel = ref(false);
const subsMode = ref('subs');

function lineupFor(teamId) {
  return teamId === props.matchState.home_team_id
    ? props.homeLineup
    : props.awayLineup;
}

function formationOrder(lineup) {
  const formation = getFormations(props.sportType)[lineup?.formation_name];
  return formation ? formation.positions : [];
}

function changesFor(teamId) {
  return changesOf(
    pitchTimeline(props.pitchEvents, props.events, teamId).map(toPitchEvent)
  );
}

// { slots, vacated } now, or null with no lineup saved.
function pitchNow(teamId) {
  const lineup = lineupFor(teamId);
  const start = startingPitch(lineup, formationOrder(lineup));
  return start ? replay(start, changesFor(teamId)) : null;
}

const subTeams = computed(() =>
  [
    [props.matchState.home_team_id, props.matchState.home_team_name],
    [props.matchState.away_team_id, props.matchState.away_team_name],
  ].map(([id, name]) => {
    const now = pitchNow(id);
    return {
      id,
      name,
      order: formationOrder(lineupFor(id)).map(p => p.position),
      pitch: now ? now.slots : null,
      vacated: now ? now.vacated : {},
      roster:
        id === props.matchState.home_team_id
          ? homeRoster.value
          : awayRoster.value,
      sentOff: sentOff(changesFor(id)),
    };
  })
);

function openSubs(mode) {
  subsMode.value = mode;
  showSubsPanel.value = true;
  if (!lineupsLoaded.value || !rostersLoaded.value) loadLineupsAndRosters();
}

// Handle lineup save
// Before kickoff, ask about anyone sent off in the team's last match: what a
// red costs differs by competition, so MT asks rather than decides (SB-2118).
async function confirmEligibility(teamId, positions) {
  if (props.matchState.kickoff_time || !props.fetchSuspensionRisk)
    return positions;
  const risk = await props.fetchSuspensionRisk(teamId);
  const flagged = flaggedInLineup(risk, positions);
  if (!flagged.length) return positions;
  const out = new Set(
    flagged
      .filter(p => !confirm(eligibilityQuestion(p, risk.previous_match)))
      .map(p => p.player_id)
  );
  return positions.filter(p => !out.has(p.player_id));
}

async function handleSaveLineup(teamId, lineupData) {
  if (!props.saveLineup) return;

  savingLineup.value = true;
  try {
    const positions = await confirmEligibility(teamId, lineupData.positions);
    const result = await props.saveLineup(
      teamId,
      lineupData.formation_name,
      positions
    );

    if (!result.success) {
      console.error('Failed to save lineup:', result.error);
      alert(
        result.error ||
          'Failed to save lineup. Check your connection and try again.'
      );
    } else {
      editKickoffXi.value = false;
    }
  } catch (err) {
    console.error('Error saving lineup:', err);
    alert(
      err.message ||
        'Failed to save lineup. Check your connection and try again.'
    );
  } finally {
    savingLineup.value = false;
  }
}

// Compute current team roster based on selected team
// A sent-off player can't score or assist (SB-2118).
const currentTeamRoster = computed(() => {
  if (!goalTeamId.value) return [];
  const roster =
    goalTeamId.value === props.matchState.home_team_id
      ? homeRoster.value
      : awayRoster.value;
  return withoutSentOff(roster, props.events);
});

// The scorer can't assist their own goal — the API rejects that combination
// (app.py:3308-3318), so leave it out of the options rather than let it be
// picked and then error. With a lineup saved, only who is on the pitch now
// can have assisted, as on Android (SB-2119).
const assistRosterOptions = computed(() =>
  assistCandidates(
    currentTeamRoster.value,
    p => p.id,
    goalTeamId.value ? pitchNow(goalTeamId.value)?.slots || null : null,
    selectedPlayerId.value
  )
);

// A free-text scorer ("Other") has no roster id, and the API only accepts a
// roster player as assister, so there is nothing sensible to offer.
const canPickAssist = computed(
  () =>
    !!selectedPlayerId.value &&
    selectedPlayerId.value !== 'other' &&
    assistRosterOptions.value.length > 0
);

// Compute whether goal can be submitted
const canSubmitGoal = computed(() => {
  if (!goalTeamId.value) return false;
  // If a player is selected from roster
  if (selectedPlayerId.value && selectedPlayerId.value !== 'other') return true;
  // If "Other" or no roster, need a player name
  if (goalPlayerName.value.trim()) return true;
  return false;
});

// Compute default duration based on age group. U15 and up play 45-minute
// halves (SB-646 — U15 previously defaulted to 40, which silently skewed the
// clock, the halftime prompt and extra time for the whole match).
// Only a default: the 20-60 input below overrides it for tournaments and
// friendlies that play something else.
const defaultDuration = computed(() => {
  const ageGroup = props.matchState?.age_group_name?.toLowerCase() || '';
  if (ageGroup.includes('u13') || ageGroup.includes('u-13')) return 35;
  if (ageGroup.includes('u14') || ageGroup.includes('u-14')) return 40;
  // U15, U16, U17, U19 and default
  return 45;
});

const selectedDuration = ref(defaultDuration.value);

// Update selected duration when modal opens (in case age group wasn't loaded initially)
watch(showStartModal, newVal => {
  if (newVal) {
    startWarnings.value = 0;
    selectedDuration.value = defaultDuration.value;
  }
});

// Load rosters when card modal opens
watch(showCardModal, async newVal => {
  if (newVal && props.fetchRosters && !rostersLoaded.value) {
    rostersLoading.value = true;
    try {
      const rosters = await props.fetchRosters();
      homeRoster.value = rosters.home || [];
      awayRoster.value = rosters.away || [];
      rostersLoaded.value = true;
    } catch (err) {
      console.error('Failed to load rosters:', err);
    } finally {
      rostersLoading.value = false;
    }
  }
});

// Load rosters when goal modal opens, and the lineups behind the assist
// picker's current XI (SB-2119) — quietly: without them it offers everyone.
let lineupsAsked = false;
watch(showGoalModal, async newVal => {
  if (newVal && props.fetchLineups && !lineupsLoaded.value && !lineupsAsked) {
    lineupsAsked = true;
    props.fetchLineups().catch(err => {
      lineupsAsked = false;
      console.error('Failed to load lineups:', err);
    });
  }
  if (newVal && props.fetchRosters && !rostersLoaded.value) {
    rostersLoading.value = true;
    try {
      const rosters = await props.fetchRosters();
      homeRoster.value = rosters.home || [];
      awayRoster.value = rosters.away || [];
      rostersLoaded.value = true;
    } catch (err) {
      console.error('Failed to load rosters:', err);
    } finally {
      rostersLoading.value = false;
    }
  }
});

// A scorer change can leave an assist pointing at the player who now scored,
// or at someone on the team that was just switched away from. Either would be
// rejected server-side, so drop it here.
watch(selectedPlayerId, newVal => {
  if (
    !newVal ||
    newVal === 'other' ||
    selectedAssistPlayerId.value === newVal
  ) {
    selectedAssistPlayerId.value = null;
  }
});

// Handle team selection
function selectTeam(teamId) {
  goalTeamId.value = teamId;
  // Reset player selection when team changes
  selectedPlayerId.value = null;
  selectedAssistPlayerId.value = null;
  goalPlayerName.value = '';
}

// Close goal modal and reset state
function closeGoalModal() {
  showGoalModal.value = false;
  goalTeamId.value = null;
  selectedPlayerId.value = null;
  selectedAssistPlayerId.value = null;
  goalPlayerName.value = '';
  goalMessage.value = '';
}

function startMatch() {
  emit('update-clock', {
    action: 'start_first_half',
    half_duration: selectedDuration.value,
  });
  showStartModal.value = false;
}

// Format player option for dropdown - avoid showing "#33 #33" for unlinked players
function formatPlayerOption(player) {
  const jerseyNum = player.jersey_number;
  const displayName = player.display_name;

  // If display_name is empty, null, or just the shirt number (with or without #), show only shirt number
  if (
    !displayName ||
    displayName === `#${jerseyNum}` ||
    displayName === String(jerseyNum)
  ) {
    return `#${jerseyNum}`;
  }

  return `#${jerseyNum} ${displayName}`;
}

// Card modal computed and functions
const cardTeamRoster = computed(() => {
  if (!cardTeamId.value) return [];
  const roster =
    cardTeamId.value === props.matchState.home_team_id
      ? homeRoster.value
      : awayRoster.value;
  return withoutSentOff(roster, props.events);
});

// Players sent off this match, both teams, for the line under the buttons.
const sentOffPlayers = computed(() => {
  const gone = sentOffIds(props.events);
  return [...homeRoster.value, ...awayRoster.value].filter(p => gone.has(p.id));
});

// A second yellow is a sending-off; the backend records the red (SB-2116).
const secondYellowWarning = computed(() => {
  if (selectedCardType.value !== 'yellow_card') return '';
  const id = cardPlayerId.value;
  if (id == null || id === 'other' || !isSecondYellow(props.events, id))
    return '';
  const player = cardTeamRoster.value.find(p => p.id === id);
  const name = player ? formatPlayerOption(player) : 'This player';
  return `Second yellow: ${name} will be sent off (the red is recorded automatically).`;
});

const canSubmitCard = computed(() => {
  if (!cardTeamId.value || !selectedCardType.value) return false;
  // Player selected from roster
  if (cardPlayerId.value && cardPlayerId.value !== 'other') return true;
  // "Other" or no roster — need a manual name/number
  if (cardPlayerName.value.trim()) return true;
  return false;
});

function selectCardTeam(teamId) {
  cardTeamId.value = teamId;
  cardPlayerId.value = null;
  cardPlayerName.value = '';
}

function closeCardModal() {
  showCardModal.value = false;
  cardTeamId.value = null;
  cardPlayerId.value = null;
  cardPlayerName.value = '';
  selectedCardType.value = 'yellow_card';
  cardMessage.value = '';
}

function submitCard() {
  if (!canSubmitCard.value) return;

  // Determine player info to send (mirrors submitGoal)
  let playerId = null;
  let playerName = null;

  if (cardPlayerId.value && cardPlayerId.value !== 'other') {
    playerId = cardPlayerId.value;
  } else {
    playerName = cardPlayerName.value.trim();
  }

  emit('post-card', {
    teamId: cardTeamId.value,
    playerId,
    playerName,
    cardType: selectedCardType.value,
    message: cardMessage.value.trim() || null,
  });

  closeCardModal();
}

function submitGoal() {
  if (!canSubmitGoal.value) return;

  // Determine player info to send
  let playerId = null;
  let playerName;

  if (selectedPlayerId.value && selectedPlayerId.value !== 'other') {
    // Player selected from roster
    playerId = selectedPlayerId.value;
    // Find player name for display
    const player = currentTeamRoster.value.find(p => p.id === playerId);
    playerName = player?.display_name || `#${player?.jersey_number}`;
  } else {
    // Manual entry
    playerName = goalPlayerName.value.trim();
  }

  emit('post-goal', {
    teamId: goalTeamId.value,
    playerName,
    playerId,
    assistPlayerId: playerId ? selectedAssistPlayerId.value || null : null,
    message: goalMessage.value.trim() || null,
  });

  closeGoalModal();
}
</script>

<style scoped>
.admin-controls {
  padding: 12px 16px;
  background: #1e1e3f;
  border-bottom: 1px solid #333;
}

.clock-controls,
.goal-controls {
  display: flex;
  gap: 12px;
  justify-content: center;
}

.goal-controls {
  margin-top: 12px;
}

.control-button {
  flex: 1;
  max-width: 200px;
  padding: 12px 16px;
  border: none;
  border-radius: 8px;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
  min-height: 48px;
  transition: background-color 0.2s;
}

.control-button.start {
  background: #4caf50;
  color: white;
}

.control-button.start:hover {
  background: #43a047;
}

.control-button.overdue {
  background: #d32f2f;
  color: white;
}

.control-button.overdue:hover {
  background: #c62828;
}

.halftime-countdown {
  text-align: center;
  font-size: 15px;
  font-weight: 600;
  color: #ffc107;
  margin-bottom: 10px;
  font-variant-numeric: tabular-nums;
}

.halftime-countdown.overdue {
  color: #f44336;
}

.control-button.halftime {
  background: #ffc107;
  color: black;
}

.control-button.halftime:hover {
  background: #ffb300;
}

.control-button.end {
  background: #f44336;
  color: white;
}

.control-button.end:hover {
  background: #e53935;
}

.control-button.reopen {
  background: #9c27b0;
  color: white;
}

.control-button.reopen:hover {
  background: #8e24aa;
}

.control-button.rewind {
  background: transparent;
  color: #ffc107;
  border: 2px solid #ffc107;
}

.control-button.rewind:hover {
  background: rgba(255, 193, 7, 0.12);
}

.control-button.goal {
  background: #2196f3;
  color: white;
}

.control-button.goal:hover {
  background: #1e88e5;
}

.sent-off-line {
  margin: 0.5rem 0 0;
  font-size: 0.875rem;
  font-weight: 600;
  color: #b91c1c;
}

.second-yellow-warning {
  margin-top: 0.5rem;
  padding: 0.5rem 0.75rem;
  border-radius: 0.375rem;
  background: #fef2f2;
  color: #991b1b;
  font-size: 0.875rem;
  font-weight: 600;
}

.control-button.card {
  background: #ff9800;
  color: white;
}

.control-button.card:hover {
  background: #f57c00;
}

.control-button.subs {
  background: #00897b;
  color: white;
}

.control-button.subs:hover {
  background: #00796b;
}

.control-button.switch {
  background: #5e35b1;
  color: white;
}

.control-button.switch:hover {
  background: #512da8;
}

/* Four across on a phone. */
.goal-controls .control-button {
  padding-left: 6px;
  padding-right: 6px;
}

.kickoff-xi {
  padding: 8px 0;
}

.kickoff-warning {
  margin: 0 0 0.5rem;
  padding: 0.5rem 0.75rem;
  border-radius: 0.375rem;
  background: #fffbeb;
  color: #92400e;
  font-size: 0.875rem;
  font-weight: 600;
}

.edit-kickoff-button {
  margin-top: 0.5rem;
  min-height: 44px;
  padding: 0.5rem 1rem;
  border: 1px solid #d1d5db;
  border-radius: 0.375rem;
  background: #fff;
  font-weight: 600;
}

.kickoff-note {
  color: #aaa;
  font-size: 14px;
  text-align: center;
  margin-bottom: 12px;
}

/* Modal */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.8);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-overlay);
  padding: 16px;
}

.modal-content {
  background: #1e1e3f;
  border-radius: 12px;
  padding: 24px;
  width: 100%;
  max-width: 400px;
}

.modal-title {
  font-size: 20px;
  font-weight: bold;
  margin-bottom: 20px;
  text-align: center;
  color: white;
}

.confirm-text {
  color: white;
  font-size: 15px;
  text-align: center;
  margin-bottom: 12px;
  line-height: 1.4;
}

.confirm-subtext {
  color: #aaa;
  font-size: 13px;
  text-align: center;
  margin-bottom: 8px;
  line-height: 1.4;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  font-size: 14px;
  color: #aaa;
  margin-bottom: 8px;
}

.team-selector {
  display: flex;
  gap: 8px;
}

.team-button {
  flex: 1;
  padding: 12px;
  border: 2px solid #444;
  border-radius: 8px;
  background: transparent;
  color: white;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s;
  min-height: 48px;
}

.team-button.selected {
  border-color: #2196f3;
  background: rgba(33, 150, 243, 0.2);
}

.duration-presets {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}

.preset-button {
  flex: 1;
  padding: 10px 8px;
  border: 2px solid #444;
  border-radius: 8px;
  background: transparent;
  color: white;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
  min-height: 44px;
}

.preset-button.selected {
  border-color: #4caf50;
  background: rgba(76, 175, 80, 0.2);
}

.preset-button:hover:not(.selected) {
  border-color: #666;
}

.duration-input-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.duration-input {
  width: 80px;
  padding: 12px;
  border: 2px solid #444;
  border-radius: 8px;
  background: #16213e;
  color: white;
  font-size: 18px;
  font-weight: bold;
  text-align: center;
  min-height: 48px;
}

.duration-input:focus {
  outline: none;
  border-color: #4caf50;
}

.duration-input::-webkit-inner-spin-button,
.duration-input::-webkit-outer-spin-button {
  opacity: 1;
}

.duration-label {
  color: #aaa;
  font-size: 14px;
}

.text-input {
  width: 100%;
  padding: 12px;
  border: 2px solid #444;
  border-radius: 8px;
  background: #16213e;
  color: white;
  font-size: 16px;
  min-height: 48px;
}

.text-input:focus {
  outline: none;
  border-color: #2196f3;
}

.modal-actions {
  display: flex;
  gap: 12px;
  margin-top: 24px;
}

.best-of {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 12px;
}

.best-of-label {
  font-size: 14px;
  color: #bbb;
}

.best-of-stepper {
  display: flex;
  align-items: center;
  gap: 12px;
}

.stepper-button {
  width: 48px;
  height: 48px;
  border: 1px solid #555;
  border-radius: 8px;
  background: #1e1e3f;
  color: #fff;
  font-size: 22px;
  cursor: pointer;
}

.stepper-button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.best-of-value {
  flex: 1;
  text-align: center;
  font-size: 18px;
  font-weight: 700;
}

.modal-actions.stacked {
  flex-direction: column;
}

.submit-button.submit-secondary {
  background: #2196f3;
}

.cancel-button,
.submit-button {
  flex: 1;
  padding: 14px;
  border: none;
  border-radius: 8px;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
  min-height: 48px;
}

.cancel-button {
  background: #444;
  color: white;
}

.submit-button {
  background: #4caf50;
  color: white;
}

.submit-button:disabled {
  background: #666;
  cursor: not-allowed;
}

.submit-button.submit-yellow {
  background: #f9a825;
  color: black;
}

.submit-button.submit-red {
  background: #d32f2f;
}

.team-button.card-yellow.selected {
  border-color: #f9a825;
  background: rgba(249, 168, 37, 0.2);
}

.team-button.card-red.selected {
  border-color: #d32f2f;
  background: rgba(211, 47, 47, 0.2);
}

/* Player selection styles */
.player-select {
  width: 100%;
  padding: 12px;
  border: 2px solid #444;
  border-radius: 8px;
  background: #16213e;
  color: white;
  font-size: 16px;
  min-height: 48px;
  cursor: pointer;
  appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath fill='%23aaa' d='M6 8L1 3h10z'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 12px center;
}

.player-select:focus {
  outline: none;
  border-color: #2196f3;
}

.player-select option {
  background: #16213e;
  color: white;
  padding: 8px;
}

.roster-loading {
  color: #aaa;
  font-size: 14px;
  padding: 12px;
  text-align: center;
}

.no-roster-message {
  color: #888;
  font-size: 14px;
  padding: 8px 0;
}

.mt-2 {
  margin-top: 8px;
}

/* Lineup section styles */
.lineup-section {
  margin-bottom: 16px;
  border-bottom: 1px solid #333;
  padding-bottom: 16px;
}

.section-toggle {
  width: 100%;
  padding: 12px 16px;
  background: transparent;
  border: 2px solid #444;
  border-radius: 8px;
  color: white;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 8px;
  transition: all 0.2s;
}

.section-toggle:hover {
  border-color: #666;
}

.section-toggle.expanded {
  border-color: #2196f3;
  background: rgba(33, 150, 243, 0.1);
}

.toggle-icon {
  font-size: 18px;
  font-weight: bold;
  width: 20px;
  text-align: center;
}

.lineup-content {
  margin-top: 16px;
}

.team-tabs {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
}

.tab-button {
  flex: 1;
  padding: 10px 16px;
  border: 2px solid #444;
  border-radius: 8px;
  background: transparent;
  color: white;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tab-button.active {
  border-color: #2196f3;
  background: rgba(33, 150, 243, 0.2);
}

.tab-button:hover:not(.active) {
  border-color: #666;
}

.lineup-loading {
  text-align: center;
  padding: 40px;
  color: #aaa;
}

.lineup-error {
  text-align: center;
  padding: 24px;
  color: #e94560;
}

.lineup-error .retry-button {
  margin-top: 12px;
  background: #e94560;
  color: white;
  border: none;
  padding: 10px 24px;
  border-radius: 8px;
  font-size: 14px;
  cursor: pointer;
  min-height: 44px;
}
</style>
