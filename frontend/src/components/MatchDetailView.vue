<template>
  <div class="match-detail-view p-3 sm:p-5">
    <!-- Top bar: back on the left, the actions on the right (SB-1906). The
         right padding keeps them clear of the modal's pinned close button
         until the card is narrower than the window. -->
    <div class="flex flex-wrap items-center gap-2 mb-3 pr-11 xl:pr-0">
      <button
        @click="$emit('back')"
        data-testid="back-button"
        class="inline-flex items-center gap-1.5 min-h-[44px] px-2 -ml-2 text-fg-muted hover:text-fg font-semibold text-sm rounded-lg hover:bg-surface-alt transition-colors"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          class="w-4 h-4"
          aria-hidden="true"
        >
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M15 19l-7-7 7-7"
          />
        </svg>
        <span>{{ backLabel }}</span>
      </button>

      <div v-if="match" class="ml-auto flex items-center gap-2">
        <!-- SB-1800: tournament matches only, and not for someone who can
             already score this match. Outside the capture area so it never
             lands in a shared image. -->
        <LiveScoringHint v-if="isTournament && !canManageLineup" />
        <!-- SB-32: Instagram share. -->
        <button
          v-if="canShareMatchPhoto"
          @click="openIgShare"
          data-testid="ig-share-button"
          class="inline-flex items-center gap-2 h-10 px-3 sm:px-4 text-sm font-semibold rounded-lg border border-line bg-card text-fg hover:bg-surface-alt transition-colors"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            class="w-4 h-4 text-pink-600 dark:text-pink-400"
            aria-hidden="true"
          >
            <rect
              x="3"
              y="3"
              width="18"
              height="18"
              rx="5"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <circle
              cx="12"
              cy="12"
              r="4"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <circle cx="17.5" cy="6.5" r="1" fill="currentColor" />
          </svg>
          <span>Instagram</span>
        </button>
        <button
          @click="shareScoreboard"
          :disabled="shareStatus === 'copying'"
          data-testid="share-button"
          class="inline-flex items-center gap-2 h-10 px-3 sm:px-4 text-sm font-semibold rounded-lg border transition-colors"
          :class="{
            'bg-green-700 border-green-700 text-white':
              shareStatus === 'success',
            'bg-red-600 border-red-600 text-white': shareStatus === 'error',
            'border-line bg-card text-fg hover:bg-surface-alt':
              !shareStatus || shareStatus === 'copying',
          }"
        >
          <!-- Copy icon -->
          <svg
            v-if="!shareStatus"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            class="w-4 h-4"
            aria-hidden="true"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"
            />
          </svg>
          <!-- Loading spinner -->
          <svg
            v-else-if="shareStatus === 'copying'"
            class="w-4 h-4 animate-spin"
            fill="none"
            viewBox="0 0 24 24"
            aria-hidden="true"
          >
            <circle
              class="opacity-25"
              cx="12"
              cy="12"
              r="10"
              stroke="currentColor"
              stroke-width="4"
            ></circle>
            <path
              class="opacity-75"
              fill="currentColor"
              d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
            ></path>
          </svg>
          <!-- Check icon -->
          <svg
            v-else-if="shareStatus === 'success'"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            class="w-4 h-4"
            aria-hidden="true"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M5 13l4 4L19 7"
            />
          </svg>
          <!-- Error icon -->
          <svg
            v-else-if="shareStatus === 'error'"
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            class="w-4 h-4"
            aria-hidden="true"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M6 18L18 6M6 6l12 12"
            />
          </svg>
          <span v-if="!shareStatus">Copy Scoreboard</span>
          <span v-else-if="shareStatus === 'copying'">Copying...</span>
          <span v-else-if="shareStatus === 'success'">Copied!</span>
          <span v-else-if="shareStatus === 'error'">Failed</span>
        </button>
      </div>
    </div>

    <!-- Loading state -->
    <div
      v-if="loading"
      class="flex flex-col items-center justify-center py-12"
      data-testid="loading-state"
    >
      <div
        class="w-8 h-8 border-3 border-line border-t-brand-500 rounded-full animate-spin mb-3"
      ></div>
      <p class="text-fg-muted text-sm">Loading match details...</p>
    </div>

    <!-- Error state -->
    <div
      v-else-if="error"
      class="flex flex-col items-center justify-center py-12 text-center"
      data-testid="error-state"
    >
      <div
        class="w-12 h-12 rounded-full bg-red-100 dark:bg-red-900/50 flex items-center justify-center text-red-600 dark:text-red-400 text-xl font-bold mb-3"
      >
        !
      </div>
      <p class="text-fg-muted mb-3 text-sm" data-testid="error-message">
        {{ error }}
      </p>
      <button
        @click="fetchMatch"
        data-testid="retry-button"
        class="px-4 py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-lg font-medium text-sm transition-colors"
      >
        Try Again
      </button>
    </div>

    <!-- Match content -->
    <div v-else-if="match" data-testid="match-content">
      <!-- What Copy Scoreboard captures (SB-2109): the hero and the body
           below it (the open preview tab, without its tab bar). -->
      <div ref="scoreboardRef" data-testid="scoreboard-capture">
        <!-- The hero. Theme tokens, so it reads the same in light and dark
           mode (SB-1906). -->
        <div
          class="rounded-xl border border-line overflow-hidden"
          data-testid="scoreboard"
        >
          <div
            class="scoreboard bg-brand-50 dark:bg-surface-alt px-3 py-5 sm:px-8 sm:py-8"
          >
            <div
              class="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-3 sm:gap-8"
            >
              <!-- Home Team -->
              <div
                class="flex flex-col sm:flex-row items-center gap-2 sm:gap-5 text-center sm:text-left min-w-0"
              >
                <div
                  class="w-16 h-16 sm:w-24 sm:h-24 rounded-full flex items-center justify-center bg-card overflow-hidden border-2 flex-shrink-0"
                  :style="{ borderColor: homeTeamColor }"
                >
                  <img
                    v-if="match.home_team_club?.logo_url"
                    :src="match.home_team_club.logo_url"
                    :alt="`${match.home_team_name} logo`"
                    class="w-12 h-12 sm:w-20 sm:h-20 object-contain"
                  />
                  <div
                    v-else
                    class="text-lg sm:text-2xl font-bold text-fg-muted"
                  >
                    {{ getTeamInitials(match.home_team_name) }}
                  </div>
                </div>
                <div class="min-w-0">
                  <h2
                    class="text-base sm:text-2xl font-extrabold text-fg leading-tight break-words"
                  >
                    {{ match.home_team_name }}
                  </h2>
                  <span
                    class="text-[11px] font-bold text-fg-muted uppercase tracking-wider"
                    >Home</span
                  >
                  <!-- SB-1921: follow this squad for alerts. Left out of the
                     copied scoreboard image. -->
                  <div
                    v-if="match.home_team_id"
                    class="mt-2 flex justify-center sm:justify-start"
                    data-html2canvas-ignore="true"
                    data-testid="home-follow"
                  >
                    <FollowButton
                      :team-id="match.home_team_id"
                      :team-name="match.home_team_name"
                      :age-group-id="match.age_group_id || null"
                      variant="surface"
                    />
                  </div>
                </div>
              </div>

              <!-- Centre: status, then the score once there is one, otherwise
                 when the match kicks off (SB-892). -->
              <div class="flex flex-col items-center text-center min-w-[96px]">
                <div
                  v-if="match.match_status === 'live'"
                  class="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-red-600 text-white font-bold uppercase tracking-wider text-xs animate-pulse"
                  data-testid="status-badge"
                >
                  <span
                    class="w-1.5 h-1.5 rounded-full bg-white animate-ping"
                  ></span>
                  LIVE
                </div>
                <div v-else class="flex flex-wrap justify-center gap-1.5">
                  <div
                    class="inline-flex items-center px-3 py-1 rounded-full text-[11px] font-bold uppercase tracking-wider"
                    :class="statusBadgeClass"
                    data-testid="status-badge"
                  >
                    {{ match.match_status || 'scheduled' }}
                  </div>
                  <!-- SB-1801: no name or role, just the fact. -->
                  <div
                    v-if="
                      match.match_status === 'completed' &&
                      match.scoring_mode === 'live'
                    "
                    class="inline-flex items-center gap-1 px-2 py-1 rounded-full text-[10px] font-semibold uppercase tracking-wider text-fg-muted bg-card border border-line"
                    data-testid="scored-live-badge"
                  >
                    <span class="w-1.5 h-1.5 rounded-full bg-red-500"></span>
                    Scored live
                  </div>
                </div>

                <div
                  v-if="hasResult"
                  class="flex items-center gap-2 sm:gap-4 mt-3"
                  data-testid="score-display"
                >
                  <span
                    class="score-number text-5xl sm:text-7xl font-extrabold text-fg tabular-nums leading-none"
                    data-testid="home-score"
                  >
                    {{ match.home_score }}
                  </span>
                  <span class="text-2xl sm:text-4xl font-light text-fg-muted"
                    >-</span
                  >
                  <span
                    class="score-number text-5xl sm:text-7xl font-extrabold text-fg tabular-nums leading-none"
                    data-testid="away-score"
                  >
                    {{ match.away_score }}
                  </span>
                </div>
                <!-- An MLS NEXT Flex fixture cannot end level: a draw is decided
                   on penalties (SB-1020). -->
                <div
                  v-if="hasShootout"
                  class="mt-1 text-sm sm:text-base font-semibold text-fg-muted tabular-nums"
                  data-testid="penalty-display"
                >
                  {{ match.home_penalty_score }}&thinsp;–&thinsp;{{
                    match.away_penalty_score
                  }}&nbsp;pk
                </div>
                <div
                  v-if="hasResult"
                  class="mt-2 text-xs sm:text-sm font-semibold text-fg-muted"
                >
                  {{ formatDate(match.match_date) }}
                </div>
                <div v-else class="mt-3" data-testid="kickoff-display">
                  <div
                    v-if="kickoffClock"
                    class="text-3xl sm:text-6xl font-extrabold text-fg tabular-nums leading-none tracking-tight whitespace-nowrap"
                  >
                    {{ kickoffClock }}
                  </div>
                  <div
                    v-else
                    class="text-2xl sm:text-3xl font-light text-fg-muted leading-none"
                  >
                    vs
                  </div>
                  <div
                    v-if="kickoffDayLabel"
                    class="mt-2 text-xs sm:text-sm font-semibold text-fg"
                  >
                    {{ kickoffDayLabel
                    }}<span
                      v-if="kickoff?.zone"
                      class="text-fg-muted font-medium"
                      data-testid="kickoff-zone"
                    >
                      · {{ kickoff.zone }}</span
                    >
                  </div>
                  <div
                    v-if="kickoff?.yourTime"
                    class="mt-0.5 text-xs text-fg-muted"
                    data-testid="kickoff-your-time"
                  >
                    {{ kickoff.yourTime }} your time
                  </div>
                </div>
              </div>

              <!-- Away Team -->
              <div
                class="flex flex-col sm:flex-row-reverse items-center gap-2 sm:gap-5 text-center sm:text-right min-w-0"
              >
                <div
                  class="w-16 h-16 sm:w-24 sm:h-24 rounded-full flex items-center justify-center bg-card overflow-hidden border-2 flex-shrink-0"
                  :style="{ borderColor: awayTeamColor }"
                >
                  <img
                    v-if="match.away_team_club?.logo_url"
                    :src="match.away_team_club.logo_url"
                    :alt="`${match.away_team_name} logo`"
                    class="w-12 h-12 sm:w-20 sm:h-20 object-contain"
                  />
                  <div
                    v-else
                    class="text-lg sm:text-2xl font-bold text-fg-muted"
                  >
                    {{ getTeamInitials(match.away_team_name) }}
                  </div>
                </div>
                <div class="min-w-0">
                  <h2
                    class="text-base sm:text-2xl font-extrabold text-fg leading-tight break-words"
                  >
                    {{ match.away_team_name }}
                  </h2>
                  <span
                    class="text-[11px] font-bold text-fg-muted uppercase tracking-wider"
                    >Away</span
                  >
                  <!-- SB-1921: follow this squad for alerts. Left out of the
                     copied scoreboard image. -->
                  <div
                    v-if="match.away_team_id"
                    class="mt-2 flex justify-center sm:justify-end"
                    data-html2canvas-ignore="true"
                    data-testid="away-follow"
                  >
                    <FollowButton
                      :team-id="match.away_team_id"
                      :team-name="match.away_team_name"
                      :age-group-id="match.age_group_id || null"
                      variant="surface"
                    />
                  </div>
                </div>
              </div>
            </div>

            <!-- Countdown to kickoff -->
            <div
              v-if="
                (match.match_status === 'scheduled' ||
                  match.match_status === 'tbd') &&
                match.scheduled_kickoff &&
                !countdown.expired
              "
              class="flex justify-center mt-5"
              data-testid="countdown"
            >
              <div
                class="inline-flex items-baseline gap-2 px-4 py-2 rounded-lg bg-card border border-line tabular-nums"
              >
                <span class="text-xs sm:text-sm text-fg-muted"
                  >Kicks off in</span
                >
                <span class="text-sm sm:text-base font-bold text-fg">
                  <template v-if="countdown.days > 0"
                    >{{ countdown.days }}
                    {{ countdown.days === 1 ? 'day' : 'days' }}
                  </template>
                  {{ String(countdown.hours).padStart(2, '0') }} hrs
                  {{ String(countdown.minutes).padStart(2, '0') }} min
                </span>
              </div>
            </div>

            <!-- Goal Scorers -->
            <div
              v-if="homeGoals.length || awayGoals.length"
              class="flex justify-center gap-4 mt-5 pt-4 border-t border-line"
            >
              <div class="flex-1 text-right max-w-[220px]">
                <div
                  v-for="goal in homeGoals"
                  :key="goal.id"
                  class="text-sm text-fg mb-1"
                >
                  {{ goal.player_name }} {{ formatMinute(goal) }}
                </div>
              </div>
              <div class="w-px bg-line flex-shrink-0"></div>
              <div class="flex-1 text-left max-w-[220px]">
                <div
                  v-for="goal in awayGoals"
                  :key="goal.id"
                  class="text-sm text-fg mb-1"
                >
                  {{ goal.player_name }} {{ formatMinute(goal) }}
                </div>
              </div>
            </div>

            <!-- Cards -->
            <div
              v-if="homeCards.length || awayCards.length"
              class="flex justify-center gap-4 mt-3 pt-3 border-t border-line"
            >
              <div class="flex-1 text-right max-w-[220px]">
                <div
                  v-for="card in homeCards"
                  :key="card.id"
                  class="text-sm text-fg mb-1"
                >
                  {{ card.player_name }}
                  <svg
                    width="10"
                    height="14"
                    viewBox="0 0 24 24"
                    class="inline-block align-middle mx-0.5"
                    aria-hidden="true"
                  >
                    <rect
                      x="4"
                      width="16"
                      height="24"
                      rx="2"
                      :fill="
                        card.event_type === 'red_card' ? '#EA3323' : '#FBBF24'
                      "
                    />
                  </svg>
                  {{ formatMinute(card) }}
                </div>
              </div>
              <div class="w-px bg-line flex-shrink-0"></div>
              <div class="flex-1 text-left max-w-[220px]">
                <div
                  v-for="card in awayCards"
                  :key="card.id"
                  class="text-sm text-fg mb-1"
                >
                  {{ card.player_name }}
                  <svg
                    width="10"
                    height="14"
                    viewBox="0 0 24 24"
                    class="inline-block align-middle mx-0.5"
                    aria-hidden="true"
                  >
                    <rect
                      x="4"
                      width="16"
                      height="24"
                      rx="2"
                      :fill="
                        card.event_type === 'red_card' ? '#EA3323' : '#FBBF24'
                      "
                    />
                  </svg>
                  {{ formatMinute(card) }}
                </div>
              </div>
            </div>

            <!-- Penalty shootout, kick by kick (SB-2133): only with a PK
                 score and recorded kicks; an unrecorded kicker is "—". -->
            <div
              v-if="shootoutKicks"
              class="mt-3 pt-3 border-t border-line"
              data-testid="match-shootout"
            >
              <div
                class="text-center text-[11px] font-semibold uppercase tracking-wider text-fg-muted mb-2"
              >
                Penalties
              </div>
              <div class="flex justify-center gap-4">
                <div class="flex-1 text-right max-w-[220px]">
                  <div
                    v-for="kick in shootoutKicks.home"
                    :key="kick.id"
                    class="text-sm text-fg mb-1"
                    data-testid="match-shootout-home"
                  >
                    <span
                      v-if="kick.savedBy"
                      class="text-xs text-fg-muted"
                      data-testid="match-shootout-save"
                      >saved by {{ kick.savedBy }} ·</span
                    >
                    {{ kick.playerName || '—' }}
                    <span
                      class="inline-flex items-center justify-center w-4 h-4 ml-1 rounded-full text-[10px] font-bold align-middle"
                      :class="
                        kick.scored
                          ? 'bg-green-500 text-green-950'
                          : 'bg-red-500 text-white'
                      "
                      :aria-label="kick.scored ? 'scored' : 'missed'"
                      >{{ kick.scored ? '✓' : '✕' }}</span
                    >
                  </div>
                </div>
                <div class="w-px bg-line flex-shrink-0"></div>
                <div class="flex-1 text-left max-w-[220px]">
                  <div
                    v-for="kick in shootoutKicks.away"
                    :key="kick.id"
                    class="text-sm text-fg mb-1"
                    data-testid="match-shootout-away"
                  >
                    <span
                      class="inline-flex items-center justify-center w-4 h-4 mr-1 rounded-full text-[10px] font-bold align-middle"
                      :class="
                        kick.scored
                          ? 'bg-green-500 text-green-950'
                          : 'bg-red-500 text-white'
                      "
                      :aria-label="kick.scored ? 'scored' : 'missed'"
                      >{{ kick.scored ? '✓' : '✕' }}</span
                    >
                    {{ kick.playerName || '—' }}
                    <span
                      v-if="kick.savedBy"
                      class="text-xs text-fg-muted"
                      data-testid="match-shootout-save"
                      >· saved by {{ kick.savedBy }}</span
                    >
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Match details: one wrapping line under the hero, not a box with
             the same weight as the kickoff (SB-1906). -->
          <dl
            class="flex flex-wrap justify-center gap-x-5 gap-y-1.5 px-4 py-3 bg-card border-t border-line text-xs sm:text-sm"
            data-testid="match-meta"
          >
            <div
              v-for="item in metaItems"
              :key="item.label"
              class="flex gap-1.5 min-w-0"
              :data-testid="`match-meta-${item.key}`"
            >
              <dt class="text-fg-muted">{{ item.label }}</dt>
              <dd class="m-0 font-semibold text-fg break-words">
                {{ item.value }}
              </dd>
            </div>
          </dl>
        </div>

        <!-- Body: Match of the Week, then the preview across the full width.
           Starting lineups are one of its tabs (SB-1915). -->
        <div v-if="hasMain" class="mt-4 sm:mt-6 flex flex-col gap-4">
          <!-- Match of the Week (SB-1577) -->
          <section
            v-if="isMotw && (motwBlurb || motwHasReasons)"
            class="rounded-xl border border-amber-300 dark:border-amber-700 bg-amber-50 dark:bg-amber-950/40 px-4 py-3 flex flex-col gap-2"
            data-testid="motw-detail"
          >
            <span
              class="text-xs font-bold uppercase tracking-wider text-amber-700 dark:text-amber-300"
            >
              <span aria-hidden="true">◆</span> Match of the Week
            </span>
            <p
              v-if="motwBlurb"
              class="m-0 text-sm text-fg"
              data-testid="motw-detail-blurb"
            >
              {{ motwBlurb }}
            </p>
            <MotwReasons :reasons="motwReasons" />
          </section>
          <!-- Match Preview (scheduled/tbd matches only) -->
          <div v-if="isUpcoming" data-testid="match-preview-section">
            <MatchPreview
              :homeTeamId="match.home_team_id"
              :homeTeamName="match.home_team_name"
              :awayTeamId="match.away_team_id"
              :awayTeamName="match.away_team_name"
              :seasonId="match.season_id"
              :ageGroupId="match.age_group_id"
              :matchTypeId="match.match_type_id"
              :matchId="match.id"
              :tournamentId="match.tournament_id ?? null"
              :lineup-tab="showLineupTab"
            >
              <template #lineup>
                <section data-testid="lineup-section">
                  <div
                    v-if="lineupDataLoading"
                    class="text-fg-muted text-sm text-center py-6"
                  >
                    Loading lineups...
                  </div>
                  <template v-else>
                    <!-- A manager with no roster for either team: say what to do -->
                    <p
                      v-if="
                        canManageLineup &&
                        rostersLoaded &&
                        !homeRoster.length &&
                        !awayRoster.length &&
                        !lineupSet
                      "
                      class="m-0 mb-3 text-fg-muted text-sm"
                      data-testid="no-roster-message"
                    >
                      Neither team has a roster yet. Add players to a team
                      roster to set lineups.
                    </p>
                    <div class="flex gap-2 mb-3">
                      <button
                        v-for="t in lineupTeams"
                        :key="t.side"
                        type="button"
                        @click="activeLineupTab = t.side"
                        :data-testid="`lineup-tab-${t.side}`"
                        :aria-pressed="activeLineupTab === t.side"
                        class="flex-1 min-h-[44px] py-2 px-3 text-sm font-semibold rounded-lg border-2 transition-colors truncate"
                        :class="
                          activeLineupTab === t.side
                            ? 'border-brand-600 bg-brand-50 text-brand-700 dark:border-brand-300 dark:bg-brand-900/40 dark:text-brand-200'
                            : 'border-line text-fg-muted hover:text-fg'
                        "
                      >
                        {{ t.name }}
                      </button>
                    </div>

                    <!-- The pitch is drawn dark in both themes, as in live scoring. -->
                    <div class="rounded-lg bg-slate-900 p-2 sm:p-4">
                      <template v-for="t in lineupTeams" :key="t.side">
                        <div v-if="activeLineupTab === t.side">
                          <template v-if="t.canEdit">
                            <div
                              v-if="!t.roster.length"
                              class="text-slate-300 text-sm text-center py-4"
                              :data-testid="`no-roster-${t.side}`"
                            >
                              No roster available for {{ t.name }}.
                            </div>
                            <LineupManager
                              v-else
                              :team-id="t.id"
                              :team-name="t.name"
                              :roster="t.roster"
                              :initial-lineup="t.lineup"
                              :saving="savingLineup"
                              :sport-type="sportType"
                              @save="handleSaveLineup(t.id, $event)"
                            />
                          </template>
                          <LineupPitch
                            v-else
                            :lineup="t.lineup"
                            :team-name="t.name"
                            :sport-type="sportType"
                          />
                        </div>
                      </template>
                    </div>
                  </template>
                </section>
              </template>
            </MatchPreview>
          </div>
        </div>
      </div>
      <!-- End capture area -->

      <!-- Post-Match Stats Editor (completed matches, authorized users only) -->
      <PostMatchEditor
        v-if="canManageLineup && match.match_status === 'completed'"
        :match-id="matchId"
        :match="match"
        :events="events"
        @events-changed="fetchMatch"
      />

      <!-- Screen reader description -->
      <span class="sr-only">
        {{ match.home_team_name }} {{ match.home_score ?? 'no score' }} versus
        {{ match.away_team_name }} {{ match.away_score ?? 'no score' }}. Match
        status: {{ match.match_status || 'scheduled' }}.
        {{ match.match_type_name }} match on {{ formatDate(match.match_date) }}.
      </span>

      <!-- SB-32: Instagram share modal -->
      <IgShareModal
        :open="igShareOpen"
        :match="match"
        :events="events"
        :can-persist-photo="canPersistMatchPhoto"
        :viewer-team-id="viewerTeamId"
        :viewer-club-id="viewerClubId"
        :is-motw="isMotw"
        :blurb="motwBlurb"
        :week-number="motwWeekNumber"
        @close="closeIgShare"
        @photo-uploaded="onPhotoUploaded"
      />
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue';
import { subscribeToMatch } from '@/composables/useMatchRealtime';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import html2canvas from 'html2canvas';
import {
  paintedBackground,
  withHtml2canvasBaselineFix,
} from '../utils/igCapture';
import { useMatchLineup } from '../composables/useMatchLineup';
import LineupManager from './live/LineupManager.vue';
import PostMatchEditor from './PostMatchEditor.vue';
import MatchPreview from './MatchPreview.vue';
import IgShareModal from './IgShareModal.vue';
import MotwReasons from './MotwReasons.vue';
import { hasReasons } from '../utils/featuredReasons';
import { roundLabel } from '../utils/tournamentRounds';
import { heroKickoff } from '../utils/matchHero';
import LiveScoringHint from './match/LiveScoringHint.vue';
import LineupPitch from './match/LineupPitch.vue';
import FollowButton from './notifications/FollowButton.vue';
import { shootoutRows } from '../utils/shootout';

export default {
  name: 'MatchDetailView',
  components: {
    LineupManager,
    PostMatchEditor,
    MatchPreview,
    IgShareModal,
    MotwReasons,
    LiveScoringHint,
    LineupPitch,
    FollowButton,
  },
  props: {
    matchId: {
      type: [Number, String],
      required: true,
    },
    // Where "back" actually goes. This view is reached inline from the Matches
    // tab and as a modal from Tournaments, so a hardcoded "Back to Matches"
    // was wrong in the second case (SB-890).
    backLabel: {
      type: String,
      default: 'Back to Matches',
    },
    // Opened from the Match of the Week hero's share button (SB-1010): the
    // person already said what they wanted, so don't make them find the
    // button again. Only honoured once the match has actually loaded — the
    // modal takes the match as a required prop.
    autoOpenShare: {
      type: Boolean,
      default: false,
    },
    // SB-1010: passed down so the share modal can offer — and open on — the
    // Match of the Week card. Only the caller knows this, since the match
    // itself carries no MOTW flag.
    isMotw: {
      type: Boolean,
      default: false,
    },
    motwBlurb: {
      type: String,
      default: null,
    },
    // [{text, kind}] or null (SB-1577).
    motwReasons: {
      type: Array,
      default: null,
    },
    motwWeekNumber: {
      type: Number,
      default: null,
    },
  },
  emits: ['back'],
  setup(props) {
    const authStore = useAuthStore();
    const loading = ref(true);
    const error = ref(null);
    const match = ref(null);
    const events = ref([]);
    const scoreboardRef = ref(null);
    const shareStatus = ref(null); // 'copying', 'success', 'error'
    const igShareOpen = ref(false);

    // Countdown timer for upcoming matches
    // Only these statuses can carry a real scoreline. A `scheduled` match with
    // stored zeros is not a 0-0 draw (SB-886), so the centre slot must not
    // treat it as a result.
    const SCORED_STATUSES = ['completed', 'in_progress', 'forfeit'];

    const hasResult = computed(
      () =>
        !!match.value &&
        SCORED_STATUSES.includes(match.value.match_status) &&
        match.value.home_score !== null &&
        match.value.home_score !== undefined &&
        match.value.away_score !== null &&
        match.value.away_score !== undefined
    );

    // Shown only alongside a real result, and only as a pair: half a shootout
    // is not a shootout, and the DB stores both columns or neither.
    const hasShootout = computed(
      () =>
        hasResult.value &&
        match.value.home_penalty_score !== null &&
        match.value.home_penalty_score !== undefined &&
        match.value.away_penalty_score !== null &&
        match.value.away_penalty_score !== undefined
    );

    // Kickoff takes the centre slot when there is no result. It is the thing
    // the preview is opened for, and it used to sit in a six-cell grid with
    // the same weight as "Season".
    // Venue time for a tournament match, as its schedule shows it (SB-1906).
    const kickoff = computed(() => heroKickoff(match.value));
    const kickoffClock = computed(() => kickoff.value?.clock || null);

    const kickoffDayLabel = computed(() => {
      const raw = match.value?.match_date;
      if (!raw) return null;
      const date = new Date(`${String(raw).slice(0, 10)}T00:00:00`);
      if (Number.isNaN(date.getTime())) return null;
      const startOfDay = d => {
        const x = new Date(d);
        x.setHours(0, 0, 0, 0);
        return x;
      };
      const delta = Math.round(
        (startOfDay(date) - startOfDay(new Date())) / 86400000
      );
      const weekday = date.toLocaleDateString('en-US', {
        weekday: 'short',
        day: 'numeric',
        month: 'short',
      });
      if (delta === 0) return `Today · ${weekday}`;
      if (delta === 1) return `Tomorrow · ${weekday}`;
      return weekday;
    });

    const countdown = ref({ days: 0, hours: 0, minutes: 0, expired: false });
    let countdownTimer = null;

    const updateCountdown = () => {
      const kickoff = match.value?.scheduled_kickoff;
      if (!kickoff) return;
      const diff = new Date(kickoff) - Date.now();
      if (diff <= 0) {
        countdown.value = { days: 0, hours: 0, minutes: 0, expired: true };
        clearInterval(countdownTimer);
        return;
      }
      countdown.value = {
        days: Math.floor(diff / 86400000),
        hours: Math.floor((diff % 86400000) / 3600000),
        minutes: Math.floor((diff % 3600000) / 60000),
        expired: false,
      };
    };

    // Get home team primary color for glow effect
    const homeTeamColor = computed(() => {
      return match.value?.home_team_club?.primary_color || '#3B82F6';
    });

    // Get away team primary color for glow effect
    const awayTeamColor = computed(() => {
      return match.value?.away_team_club?.primary_color || '#EF4444';
    });

    // Get league name from division object
    const leagueName = computed(() => {
      return match.value?.division?.leagues?.name || null;
    });

    // Tournament matches have no division; show the bracket round instead.
    const isTournament = computed(
      () => match.value?.match_type_name === 'Tournament'
    );
    const tournamentRoundLabel = computed(() =>
      roundLabel(match.value?.tournament_round)
    );

    // The facts under the hero, one wrapping line (SB-1906). Each is left out
    // when the match has no value for it, never shown blank.
    const metaItems = computed(() => {
      const m = match.value;
      if (!m) return [];
      const known = v => v && v !== 'Unknown';
      const items = [];
      const add = (key, label, value) => {
        if (known(value)) items.push({ key, label, value });
      };
      if (hasResult.value) {
        add('kickoff', 'Kickoff', formatLocalTime(m.scheduled_kickoff));
      }
      add('venue', 'Venue', m.location);
      // Only what tells this match apart: the tournament, "Type: Tournament"
      // and the season are already plain from the page around it (SB-1908).
      if (isTournament.value) {
        add('group', 'Group', m.tournament_group);
        add('round', 'Round', tournamentRoundLabel.value);
      } else {
        add('type', 'Type', m.match_type_name || 'League');
      }
      add('age', 'Age Group', m.age_group_name);
      add('league', 'League', leagueName.value);
      if (!isTournament.value && m.match_type_name !== 'Friendly') {
        add('division', 'Division', m.division_name);
      }
      return items;
    });

    const isUpcoming = computed(
      () =>
        match.value?.match_status === 'scheduled' ||
        match.value?.match_status === 'tbd'
    );

    // Determine sport type from match data
    const sportType = computed(() => {
      return (
        match.value?.sport_type ||
        match.value?.division?.leagues?.sport_type ||
        'soccer'
      );
    });

    // Filter goals by team
    const homeGoals = computed(() => {
      return events.value
        .filter(
          e =>
            e.event_type === 'goal' && e.team_id === match.value?.home_team_id
        )
        .sort((a, b) => (a.match_minute || 0) - (b.match_minute || 0));
    });

    const awayGoals = computed(() => {
      return events.value
        .filter(
          e =>
            e.event_type === 'goal' && e.team_id === match.value?.away_team_id
        )
        .sort((a, b) => (a.match_minute || 0) - (b.match_minute || 0));
    });

    // Filter cards by team
    const homeCards = computed(() => {
      return events.value
        .filter(
          e =>
            ['red_card', 'yellow_card'].includes(e.event_type) &&
            e.team_id === match.value?.home_team_id
        )
        .sort((a, b) => (a.match_minute || 0) - (b.match_minute || 0));
    });

    const awayCards = computed(() => {
      return events.value
        .filter(
          e =>
            ['red_card', 'yellow_card'].includes(e.event_type) &&
            e.team_id === match.value?.away_team_id
        )
        .sort((a, b) => (a.match_minute || 0) - (b.match_minute || 0));
    });

    // Shootout kicks per side, in the order taken (SB-2133). Null unless the
    // match has a PK score and at least one recorded kick.
    const shootoutKicks = computed(() => {
      if (!hasShootout.value) return null;
      const kicks = events.value
        .filter(e => e?.event_type === 'penalty_kick')
        .slice()
        .sort(
          (a, b) =>
            String(a.created_at || '').localeCompare(
              String(b.created_at || '')
            ) || (a.id ?? 0) - (b.id ?? 0)
        );
      const rows = shootoutRows(
        kicks,
        match.value?.home_team_id,
        match.value?.away_team_id
      );
      return rows.home.length || rows.away.length ? rows : null;
    });

    // Format minute display (e.g., "22'" or "90+5'")
    const formatMinute = goal => {
      if (!goal.match_minute) return '';
      if (goal.extra_time) {
        return `${goal.match_minute}+${goal.extra_time}'`;
      }
      return `${goal.match_minute}'`;
    };

    // Status badge class based on match status
    const statusBadgeClass = computed(() => {
      const status = match.value?.match_status || 'scheduled';
      const classes = {
        completed:
          'bg-green-100 text-green-800 dark:bg-green-900/50 dark:text-green-300',
        scheduled:
          'bg-brand-100 text-brand-700 dark:bg-brand-900/60 dark:text-brand-200',
        postponed:
          'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/50 dark:text-yellow-300',
        cancelled:
          'bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-300',
        forfeit:
          'bg-orange-100 text-orange-800 dark:bg-orange-900/50 dark:text-orange-300',
      };
      return classes[status] || classes.scheduled;
    });

    // Get team initials for fallback logo
    const getTeamInitials = teamName => {
      if (!teamName) return '?';
      return teamName
        .split(' ')
        .map(word => word[0])
        .join('')
        .substring(0, 3)
        .toUpperCase();
    };

    // Format date for display
    const formatDate = dateString => {
      if (!dateString) return '';
      const date = new Date(dateString + 'T00:00:00');
      return date.toLocaleDateString('en-US', {
        weekday: 'short',
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      });
    };

    // Format UTC datetime to local time display
    const formatLocalTime = isoString => {
      if (!isoString) return null;
      const date = new Date(isoString);
      return date.toLocaleTimeString('en-US', {
        hour: 'numeric',
        minute: '2-digit',
        hour12: true,
      });
    };

    // Fetch match events (goals, etc.)
    const fetchEvents = async () => {
      try {
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/matches/${props.matchId}/live/events`
        );
        events.value = data || [];
      } catch (err) {
        // Events might not exist for older matches, that's ok
        console.log('No events found for match:', err.message);
        events.value = [];
      }
    };

    // Fetch match details
    const fetchMatch = async () => {
      loading.value = true;
      error.value = null;

      try {
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/matches/${props.matchId}`
        );
        match.value = data;
        // Also fetch events for completed/live matches
        if (data.match_status === 'completed' || data.match_status === 'live') {
          await fetchEvents();
        }
      } catch (err) {
        console.error('Error fetching match:', err);
        if (err.message?.includes('401') || err.message?.includes('403')) {
          error.value = 'You must be logged in to view match details';
        } else if (err.message?.includes('404')) {
          error.value = 'Match not found';
        } else {
          error.value = 'Failed to load match details';
        }
      } finally {
        loading.value = false;
      }
    };

    // Watch for matchId changes
    watch(
      () => props.matchId,
      () => {
        fetchMatch();
      }
    );

    // Start/stop countdown timer as match loads
    watch(match, m => {
      clearInterval(countdownTimer);
      if (
        m?.scheduled_kickoff &&
        (m.match_status === 'scheduled' || m.match_status === 'tbd')
      ) {
        updateCountdown();
        countdownTimer = setInterval(updateCountdown, 30000);
      }
    });

    // ── SB-66: Realtime updates ──
    // Subscribe whenever a match is loaded so score/status changes posted
    // from another device land here without a manual refresh. The Supabase
    // payload only carries raw matches-table columns, so refresh by
    // re-fetching to keep joined display fields fresh too.
    let matchRealtimeHandle = null;

    function ensureMatchRealtime(matchId) {
      if (matchRealtimeHandle) {
        matchRealtimeHandle.unsubscribe();
        matchRealtimeHandle = null;
      }
      if (matchId == null) return;
      matchRealtimeHandle = subscribeToMatch(matchId, () => {
        // Re-fetch on any change so joined data (teams, club, events) stays
        // consistent. Cheap because /api/matches/{id} is keyed and tiny.
        fetchMatch();
      });
    }

    watch(
      () => props.matchId,
      newId => ensureMatchRealtime(newId),
      { immediate: false }
    );

    onMounted(async () => {
      await fetchMatch();
      if (props.autoOpenShare && match.value) {
        igShareOpen.value = true;
      }
      ensureMatchRealtime(props.matchId);
    });

    onUnmounted(() => {
      clearInterval(countdownTimer);
      if (matchRealtimeHandle) {
        matchRealtimeHandle.unsubscribe();
        matchRealtimeHandle = null;
      }
    });

    // Share scoreboard as image to clipboard
    const shareScoreboard = async () => {
      if (!scoreboardRef.value) return;

      shareStatus.value = 'copying';

      try {
        // Text otherwise lands a line low in the PNG (SB-2109), as it did
        // on the Instagram cards: see withHtml2canvasBaselineFix.
        const canvas = await withHtml2canvasBaselineFix(() =>
          html2canvas(scoreboardRef.value, {
            // The page's own background: no transparent gaps between the
            // hero and the tab below it, light or dark.
            backgroundColor: paintedBackground(scoreboardRef.value),
            scale: 2, // Higher resolution
            logging: false,
            useCORS: true, // Enable CORS for cross-origin images (logos)
            allowTaint: false, // Don't taint canvas (safer)
          })
        );

        canvas.toBlob(async blob => {
          try {
            await navigator.clipboard.write([
              new ClipboardItem({ 'image/png': blob }),
            ]);
            shareStatus.value = 'success';
            setTimeout(() => {
              shareStatus.value = null;
            }, 2000);
          } catch (err) {
            console.error('Failed to copy to clipboard:', err);
            shareStatus.value = 'error';
            setTimeout(() => {
              shareStatus.value = null;
            }, 2000);
          }
        }, 'image/png');
      } catch (err) {
        console.error('Failed to capture scoreboard:', err);
        shareStatus.value = 'error';
        setTimeout(() => {
          shareStatus.value = null;
        }, 2000);
      }
    };

    // --- Pre-match lineup management ---
    const {
      homeRoster,
      awayRoster,
      homeLineup,
      awayLineup,
      fetchTeamRosters,
      fetchLineups,
      saveLineup,
    } = useMatchLineup(props.matchId, match);

    // Permission: may the viewer set this team's lineup? The same rule as the
    // backend (SB-1915): admins any team, a team manager their own team, a
    // club manager their club's teams.
    const canEditLineupFor = teamId => {
      const m = match.value;
      if (!m || teamId == null) return false;
      if (!authStore.isAuthenticated.value) return false;
      if (authStore.isAdmin.value) return true;
      if (authStore.isTeamManager.value) {
        return authStore.userTeamId.value === teamId;
      }
      if (authStore.isClubManager.value) {
        const clubId = authStore.userClubId?.value;
        const teamClub =
          teamId === m.home_team_id
            ? m.home_team_club?.id
            : teamId === m.away_team_id
              ? m.away_team_club?.id
              : null;
        return clubId != null && teamClub === clubId;
      }
      return false;
    };

    // Can the viewer manage this match at all: either team's lineup.
    const canManageLineup = computed(
      () =>
        canEditLineupFor(match.value?.home_team_id) ||
        canEditLineupFor(match.value?.away_team_id)
    );

    // SB-659: Sharing and persisting are different permissions, and this
    // used to conflate them.
    //
    // Generating the card is read-only — IgShareModal renders from a local
    // object URL and rasterises in the browser, so it is just a picture of
    // data the viewer can already see. Anyone signed in may do it, players
    // very much included: they are the people most likely to post about
    // their own match, and a shared card is MT's best route to recruiting
    // the next team manager. Gating that on edit rights worked against the
    // whole point of the feature.
    //
    // Writing the photo onto the match (POST /api/matches/{id}/photo) is a
    // different matter — it persists to R2, everyone sees it afterwards,
    // and these are photos of minors. That stays with the managers, via
    // canPersistMatchPhoto below.
    //
    // Sharing is scoped by affiliation rather than by role: you may make a
    // card for a match your own club or team is playing in, whatever your
    // role — fan, player, manager alike. Admins get everything. A neutral
    // signed-in user gets nothing, because a card for two clubs a person
    // has no connection to is not the sharing this feature is for.
    const isAffiliatedWithMatch = computed(() => {
      if (!match.value) return false;
      const teamId = authStore.userTeamId.value;
      if (
        teamId &&
        (teamId === match.value.home_team_id ||
          teamId === match.value.away_team_id)
      ) {
        return true;
      }
      // Club affiliation covers club managers and club fans, and also team
      // people whose club_id the store derives from their current teams.
      const clubId = authStore.userClubId.value;
      if (!clubId) return false;
      return (
        clubId === match.value.home_team_club?.id ||
        clubId === match.value.away_team_club?.id
      );
    });

    const canShareMatchPhoto = computed(
      () =>
        !!match.value &&
        authStore.isAuthenticated.value &&
        (authStore.isAdmin.value || isAffiliatedWithMatch.value)
    );
    const canPersistMatchPhoto = canManageLineup;

    // The club the viewer belongs to, when it is one of the two playing.
    // Lets a club fan with no team_id still get their own club's colors.
    const viewerClubId = computed(() => {
      const clubId = authStore.userClubId.value;
      if (!clubId || !match.value) return null;
      return clubId === match.value.home_team_club?.id ||
        clubId === match.value.away_team_club?.id
        ? clubId
        : null;
    });

    // Which of the two teams, if either, the viewer belongs to. Drives the
    // default accent color: a player or manager posting about their own
    // match wants their own club's colors without having to ask for them.
    // Null for admins and neutrals, who fall back to automatic resolution.
    const viewerTeamId = computed(() => {
      const teamId = authStore.userTeamId.value;
      if (!teamId || !match.value) return null;
      return teamId === match.value.home_team_id ||
        teamId === match.value.away_team_id
        ? teamId
        : null;
    });

    const openIgShare = () => {
      igShareOpen.value = true;
    };
    const closeIgShare = () => {
      igShareOpen.value = false;
    };
    const onPhotoUploaded = uploaded => {
      // Mirror the persisted photo back onto the local match so subsequent
      // refreshes show it without a refetch.
      if (match.value && uploaded?.photo_key) {
        match.value = {
          ...match.value,
          photo_url: uploaded.photo_url,
          photo_key: uploaded.photo_key,
        };
      }
    };

    // Lineup state (SB-1915). Lineups load for everyone signed in on an
    // upcoming match, since a fan sees the tab once one is set; rosters load
    // only for the people who can edit.
    const activeLineupTab = ref('home');
    const rostersLoaded = ref(false);
    const lineupsLoaded = ref(false);
    const lineupDataLoading = ref(false);
    const savingLineup = ref(false);

    const loadLineupData = async () => {
      if (!match.value || !isUpcoming.value) return;
      if (!authStore.isAuthenticated.value || lineupDataLoading.value) return;
      const wantLineups = !lineupsLoaded.value;
      const wantRosters = canManageLineup.value && !rostersLoaded.value;
      if (!wantLineups && !wantRosters) return;
      lineupDataLoading.value = true;
      try {
        await Promise.all([
          wantLineups ? fetchLineups() : null,
          wantRosters ? fetchTeamRosters() : null,
        ]);
        if (wantLineups) lineupsLoaded.value = true;
        if (wantRosters) rostersLoaded.value = true;
      } catch (err) {
        console.error('Failed to load lineups and rosters:', err);
      } finally {
        lineupDataLoading.value = false;
      }
    };
    watch(
      () => [match.value?.id, canManageLineup.value, isUpcoming.value],
      loadLineupData
    );

    const lineupHasPlayers = lineup => (lineup?.positions?.length || 0) > 0;
    const lineupSet = computed(
      () =>
        lineupHasPlayers(homeLineup.value) || lineupHasPlayers(awayLineup.value)
    );
    // Managers always see the tab, to set it; everyone else once it is set.
    const showLineupTab = computed(
      () => isUpcoming.value && (canManageLineup.value || lineupSet.value)
    );

    // Handle lineup save from LineupManager component
    const handleSaveLineup = async (teamId, lineupData) => {
      savingLineup.value = true;
      try {
        const result = await saveLineup(
          teamId,
          lineupData.formation_name,
          lineupData.positions
        );
        if (!result.success) {
          console.error('Failed to save lineup:', result.error);
        }
      } catch (err) {
        console.error('Error saving lineup:', err);
      } finally {
        savingLineup.value = false;
      }
    };

    const motwHasReasons = computed(() => hasReasons(props.motwReasons));

    // Body (SB-1906): the preview and the Match of the Week note.
    const hasMain = computed(
      () =>
        isUpcoming.value ||
        Boolean(props.isMotw && (props.motwBlurb || motwHasReasons.value))
    );

    // The two teams in the Lineups tab: who may edit, and what is set.
    const lineupTeams = computed(() => {
      const m = match.value;
      if (!m) return [];
      return [
        {
          side: 'home',
          id: m.home_team_id,
          name: m.home_team_name,
          roster: homeRoster.value,
          lineup: homeLineup.value,
          canEdit: canEditLineupFor(m.home_team_id),
        },
        {
          side: 'away',
          id: m.away_team_id,
          name: m.away_team_name,
          roster: awayRoster.value,
          lineup: awayLineup.value,
          canEdit: canEditLineupFor(m.away_team_id),
        },
      ];
    });

    return {
      motwHasReasons,
      hasResult,
      hasShootout,
      kickoffClock,
      kickoff,
      metaItems,
      isUpcoming,
      hasMain,
      lineupTeams,
      showLineupTab,
      lineupSet,
      kickoffDayLabel,
      loading,
      error,
      match,
      events,
      countdown,
      homeGoals,
      awayGoals,
      homeCards,
      shootoutKicks,
      awayCards,
      homeTeamColor,
      awayTeamColor,
      leagueName,
      isTournament,
      tournamentRoundLabel,
      sportType,
      statusBadgeClass,
      getTeamInitials,
      formatDate,
      formatLocalTime,
      formatMinute,
      fetchMatch,
      scoreboardRef,
      shareStatus,
      shareScoreboard,
      // IG share (SB-32)
      igShareOpen,
      canShareMatchPhoto,
      canPersistMatchPhoto,
      viewerTeamId,
      viewerClubId,
      openIgShare,
      closeIgShare,
      onPhotoUploaded,
      // Lineup
      canManageLineup,
      activeLineupTab,
      homeRoster,
      awayRoster,
      homeLineup,
      awayLineup,
      rostersLoaded,
      lineupDataLoading,
      savingLineup,
      handleSaveLineup,
    };
  },
};
</script>

<style scoped>
/* Glowing score numbers */
.score-number {
  text-shadow:
    0 0 20px rgba(255, 255, 255, 0.4),
    0 0 40px rgba(255, 255, 255, 0.2),
    0 0 60px rgba(255, 255, 255, 0.1);
}

/* Detail item styling */
.detail-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

/* Scoreboard subtle animation for live matches */
@keyframes pulse-glow {
  0%,
  100% {
    box-shadow: 0 0 20px rgba(239, 68, 68, 0.3);
  }
  50% {
    box-shadow: 0 0 40px rgba(239, 68, 68, 0.5);
  }
}

.scoreboard:has(.animate-pulse) {
  animation: pulse-glow 2s ease-in-out infinite;
}
</style>
