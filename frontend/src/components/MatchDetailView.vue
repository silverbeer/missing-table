<template>
  <div class="match-detail-view p-3 lg:p-4">
    <!-- Back button -->
    <button
      @click="$emit('back')"
      data-testid="back-button"
      class="flex items-center gap-1.5 px-2 py-1 text-fg-muted hover:text-fg font-medium text-xs mb-2 rounded hover:bg-surface-alt transition-colors"
    >
      <svg
        xmlns="http://www.w3.org/2000/svg"
        fill="none"
        viewBox="0 0 24 24"
        stroke="currentColor"
        class="w-4 h-4"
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

    <!-- Loading state -->
    <div
      v-if="loading"
      class="flex flex-col items-center justify-center py-12"
      data-testid="loading-state"
    >
      <div
        class="w-8 h-8 border-3 border-line border-t-blue-500 rounded-full animate-spin mb-3"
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
        class="w-12 h-12 rounded-full bg-red-100 flex items-center justify-center text-red-500 text-xl font-bold mb-3"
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
    <div v-else-if="match" class="max-w-7xl" data-testid="match-content">
      <div
        class="flex flex-col md:grid md:grid-cols-[2fr_3fr] md:gap-6 md:items-start"
      >
        <!-- Left column: scoreboard + share -->
        <div>
          <!-- Capture container for share -->
          <div class="bg-slate-800 rounded-lg overflow-hidden">
            <div ref="scoreboardRef" class="p-2" data-testid="scoreboard">
              <!-- Stadium Scoreboard -->
              <div
                class="scoreboard bg-gradient-to-r from-slate-800 via-slate-700 to-slate-800 rounded-lg p-3 mb-2"
              >
                <!-- LIVE indicator -->
                <div
                  v-if="match.match_status === 'live'"
                  class="flex justify-center mb-3"
                >
                  <div
                    class="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-red-600 text-white font-bold uppercase tracking-wider text-xs animate-pulse shadow-[0_0_15px_rgba(220,38,38,0.7)]"
                    data-testid="status-badge"
                  >
                    <span
                      class="w-1.5 h-1.5 rounded-full bg-white animate-ping"
                    ></span>
                    LIVE
                  </div>
                </div>

                <!-- Status badge for non-live matches -->
                <div v-else class="flex justify-center mb-3">
                  <div
                    class="inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold uppercase tracking-wider"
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
                    class="ml-2 inline-flex items-center gap-1 px-2 py-1 rounded-full text-[10px] font-semibold uppercase tracking-wider text-slate-200 bg-slate-600/60"
                    data-testid="scored-live-badge"
                  >
                    <span class="w-1.5 h-1.5 rounded-full bg-red-400"></span>
                    Scored live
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
                  class="flex justify-center gap-4 mb-3"
                  data-testid="countdown"
                >
                  <div v-if="countdown.days > 0" class="text-center">
                    <span class="text-2xl font-bold text-white block">{{
                      countdown.days
                    }}</span>
                    <span
                      class="text-[10px] text-slate-400 uppercase tracking-wider"
                      >{{ countdown.days === 1 ? 'day' : 'days' }}</span
                    >
                  </div>
                  <div class="text-center">
                    <span class="text-2xl font-bold text-white block">{{
                      String(countdown.hours).padStart(2, '0')
                    }}</span>
                    <span
                      class="text-[10px] text-slate-400 uppercase tracking-wider"
                      >hrs</span
                    >
                  </div>
                  <div class="text-center">
                    <span class="text-2xl font-bold text-white block">{{
                      String(countdown.minutes).padStart(2, '0')
                    }}</span>
                    <span
                      class="text-[10px] text-slate-400 uppercase tracking-wider"
                      >min</span
                    >
                  </div>
                </div>

                <!-- Teams and Score -->
                <div
                  class="flex flex-row items-start justify-center gap-4 lg:gap-8"
                >
                  <!-- Home Team -->
                  <div
                    class="flex flex-col items-center text-center flex-1 min-w-0"
                  >
                    <!-- Club Logo -->
                    <div
                      class="w-14 h-14 lg:w-16 lg:h-16 rounded-full flex items-center justify-center bg-white/10 backdrop-blur-sm overflow-hidden mb-2 border border-slate-500 flex-shrink-0"
                      :style="{ boxShadow: `0 0 20px ${homeTeamColor}40` }"
                    >
                      <img
                        v-if="match.home_team_club?.logo_url"
                        :src="match.home_team_club.logo_url"
                        :alt="`${match.home_team_name} logo`"
                        class="w-12 h-12 lg:w-14 lg:h-14 object-contain"
                      />
                      <div
                        v-else
                        class="text-lg lg:text-xl font-bold text-slate-400"
                      >
                        {{ getTeamInitials(match.home_team_name) }}
                      </div>
                    </div>
                    <h2
                      class="text-sm font-bold text-white mb-0.5 line-clamp-3 break-words"
                    >
                      {{ match.home_team_name }}
                    </h2>
                    <span
                      class="text-[10px] text-slate-400 uppercase tracking-wider"
                      >Home</span
                    >
                  </div>

                  <!-- Centre slot: the score once there is one, otherwise
                       when the match kicks off. A match nobody has played has
                       no score, and rendering "- - -" at 48px put a broken
                       scoreboard where the answer belongs (SB-892). -->
                  <div
                    v-if="hasResult"
                    class="flex items-center gap-2 lg:gap-3 pt-4 lg:pt-5"
                    data-testid="score-display"
                  >
                    <span
                      class="score-number text-3xl lg:text-5xl font-bold text-white"
                      data-testid="home-score"
                    >
                      {{ match.home_score }}
                    </span>
                    <span class="text-xl lg:text-2xl font-light text-slate-500"
                      >-</span
                    >
                    <span
                      class="score-number text-3xl lg:text-5xl font-bold text-white"
                      data-testid="away-score"
                    >
                      {{ match.away_score }}
                    </span>
                  </div>
                  <!-- An MLS NEXT Flex fixture cannot end level: a draw is
                       decided on penalties, and without this the page shows a
                       drawn match that the competition says has a winner
                       (SB-1020). -->
                  <div
                    v-if="hasShootout"
                    class="text-center pt-1 text-sm lg:text-base font-semibold text-slate-300 tabular-nums"
                    data-testid="penalty-display"
                  >
                    {{ match.home_penalty_score }}&thinsp;–&thinsp;{{
                      match.away_penalty_score
                    }}&nbsp;pk
                  </div>
                  <div
                    v-else
                    class="text-center pt-4 lg:pt-5 px-2"
                    data-testid="kickoff-display"
                  >
                    <div
                      v-if="kickoffClock"
                      class="text-2xl lg:text-4xl font-bold text-white tabular-nums leading-none"
                    >
                      {{ kickoffClock }}
                    </div>
                    <div
                      v-else
                      class="text-xl lg:text-2xl font-light text-slate-500 leading-none"
                    >
                      vs
                    </div>
                    <div
                      v-if="kickoffDayLabel"
                      class="text-[10px] mt-1.5 uppercase tracking-wider text-amber-400"
                    >
                      {{ kickoffDayLabel }}
                    </div>
                  </div>

                  <!-- Away Team -->
                  <div
                    class="flex flex-col items-center text-center flex-1 min-w-0"
                  >
                    <!-- Club Logo -->
                    <div
                      class="w-14 h-14 lg:w-16 lg:h-16 rounded-full flex items-center justify-center bg-white/10 backdrop-blur-sm overflow-hidden mb-2 border border-slate-500 flex-shrink-0"
                      :style="{ boxShadow: `0 0 20px ${awayTeamColor}40` }"
                    >
                      <img
                        v-if="match.away_team_club?.logo_url"
                        :src="match.away_team_club.logo_url"
                        :alt="`${match.away_team_name} logo`"
                        class="w-12 h-12 lg:w-14 lg:h-14 object-contain"
                      />
                      <div
                        v-else
                        class="text-lg lg:text-xl font-bold text-slate-400"
                      >
                        {{ getTeamInitials(match.away_team_name) }}
                      </div>
                    </div>
                    <h2
                      class="text-sm font-bold text-white mb-0.5 line-clamp-3 break-words"
                    >
                      {{ match.away_team_name }}
                    </h2>
                    <span
                      class="text-[10px] text-slate-400 uppercase tracking-wider"
                      >Away</span
                    >
                  </div>
                </div>

                <!-- Goal Scorers -->
                <div
                  v-if="homeGoals.length || awayGoals.length"
                  class="flex justify-center gap-4 mt-3 pt-3 border-t border-slate-600"
                >
                  <div class="flex-1 text-right max-w-[140px]">
                    <div
                      v-for="goal in homeGoals"
                      :key="goal.id"
                      class="text-xs text-slate-300 mb-1"
                    >
                      {{ goal.player_name }} {{ formatMinute(goal) }}
                    </div>
                  </div>
                  <div class="w-px bg-slate-600 flex-shrink-0"></div>
                  <div class="flex-1 text-left max-w-[140px]">
                    <div
                      v-for="goal in awayGoals"
                      :key="goal.id"
                      class="text-xs text-slate-300 mb-1"
                    >
                      {{ goal.player_name }} {{ formatMinute(goal) }}
                    </div>
                  </div>
                </div>

                <!-- Cards -->
                <div
                  v-if="homeCards.length || awayCards.length"
                  class="flex justify-center gap-4 mt-2 pt-2 border-t border-slate-700"
                >
                  <div class="flex-1 text-right max-w-[140px]">
                    <div
                      v-for="card in homeCards"
                      :key="card.id"
                      class="text-xs text-slate-300 mb-1"
                    >
                      {{ card.player_name }}
                      <svg
                        width="10"
                        height="14"
                        viewBox="0 0 24 24"
                        class="inline-block align-middle mx-0.5"
                      >
                        <rect
                          x="4"
                          width="16"
                          height="24"
                          rx="2"
                          :fill="
                            card.event_type === 'red_card'
                              ? '#EA3323'
                              : '#FBBF24'
                          "
                        />
                      </svg>
                      {{ formatMinute(card) }}
                    </div>
                  </div>
                  <div class="w-px bg-slate-600 flex-shrink-0"></div>
                  <div class="flex-1 text-left max-w-[140px]">
                    <div
                      v-for="card in awayCards"
                      :key="card.id"
                      class="text-xs text-slate-300 mb-1"
                    >
                      {{ card.player_name }}
                      <svg
                        width="10"
                        height="14"
                        viewBox="0 0 24 24"
                        class="inline-block align-middle mx-0.5"
                      >
                        <rect
                          x="4"
                          width="16"
                          height="24"
                          rx="2"
                          :fill="
                            card.event_type === 'red_card'
                              ? '#EA3323'
                              : '#FBBF24'
                          "
                        />
                      </svg>
                      {{ formatMinute(card) }}
                    </div>
                  </div>
                </div>
              </div>

              <!-- Match Details Card -->
              <div class="bg-slate-700/50 rounded-lg p-3">
                <h3 class="text-sm font-semibold text-white mb-3">
                  Match Details
                </h3>
                <div class="grid grid-cols-2 lg:grid-cols-3 gap-2">
                  <!-- Date and Kickoff only repeat here when the hero is
                       showing a score instead of the kickoff (SB-892). -->
                  <div v-if="hasResult" class="detail-item">
                    <span
                      class="text-[10px] text-slate-500 uppercase tracking-wider"
                      >Date</span
                    >
                    <span class="text-xs font-medium text-white">{{
                      formatDate(match.match_date)
                    }}</span>
                  </div>
                  <div
                    v-if="hasResult && formatLocalTime(match.scheduled_kickoff)"
                    class="detail-item"
                  >
                    <span
                      class="text-[10px] text-slate-500 uppercase tracking-wider"
                      >Kickoff</span
                    >
                    <span class="text-xs font-medium text-white">{{
                      formatLocalTime(match.scheduled_kickoff)
                    }}</span>
                  </div>
                  <div class="detail-item">
                    <span
                      class="text-[10px] text-slate-500 uppercase tracking-wider"
                      >Type</span
                    >
                    <span class="text-xs font-medium text-white">{{
                      match.match_type_name || 'League'
                    }}</span>
                  </div>
                  <div class="detail-item">
                    <span
                      class="text-[10px] text-slate-500 uppercase tracking-wider"
                      >Season</span
                    >
                    <span class="text-xs font-medium text-white">{{
                      match.season_name
                    }}</span>
                  </div>
                  <div class="detail-item">
                    <span
                      class="text-[10px] text-slate-500 uppercase tracking-wider"
                      >Age Group</span
                    >
                    <span class="text-xs font-medium text-white">{{
                      match.age_group_name
                    }}</span>
                  </div>
                  <div
                    v-if="isTournament && tournamentRoundLabel"
                    class="detail-item"
                  >
                    <span
                      class="text-[10px] text-slate-500 uppercase tracking-wider"
                      >Round</span
                    >
                    <span class="text-xs font-medium text-white">{{
                      tournamentRoundLabel
                    }}</span>
                  </div>
                  <div
                    v-else-if="
                      !isTournament &&
                      match.division_name &&
                      match.match_type_name !== 'Friendly'
                    "
                    class="detail-item"
                  >
                    <span
                      class="text-[10px] text-slate-500 uppercase tracking-wider"
                      >Division</span
                    >
                    <span class="text-xs font-medium text-white">{{
                      match.division_name
                    }}</span>
                  </div>
                  <div v-if="leagueName" class="detail-item">
                    <span
                      class="text-[10px] text-slate-500 uppercase tracking-wider"
                      >League</span
                    >
                    <span class="text-xs font-medium text-white">{{
                      leagueName
                    }}</span>
                  </div>
                </div>
              </div>
            </div>
            <!-- End inner capture area -->

            <!-- Copy button footer inside wrapper card -->
            <div
              class="px-3 pb-2 pt-2 border-t border-slate-700 flex justify-end gap-2"
            >
              <!-- SB-1800: tournament matches only, and not for someone who
                   can already score this match. Outside the capture area so
                   it never lands in a shared image. -->
              <LiveScoringHint
                v-if="isTournament && !canManageLineup"
                class="mr-auto"
              />
              <!-- SB-32: Instagram share. Gated to admin/club-mgr/team-mgr
                   for either team — same as backend can_edit_match. -->
              <button
                v-if="canShareMatchPhoto"
                @click="openIgShare"
                data-testid="ig-share-button"
                class="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors bg-pink-600 hover:bg-pink-700 text-white"
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                  class="w-3.5 h-3.5"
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
                class="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors"
                :class="{
                  'bg-green-600 text-white': shareStatus === 'success',
                  'bg-red-600 text-white': shareStatus === 'error',
                  'bg-gray-200 text-gray-700 hover:bg-gray-300':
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
                  class="w-3.5 h-3.5"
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
                  class="w-3.5 h-3.5 animate-spin"
                  fill="none"
                  viewBox="0 0 24 24"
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
                  class="w-3.5 h-3.5"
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
                  class="w-3.5 h-3.5"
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
          <!-- End capture container wrapper -->
        </div>
        <!-- End left column -->

        <!-- Right column: preview + lineup (expands to fill available space) -->
        <div class="mt-4 md:mt-0">
          <!-- Match of the Week (SB-1577): the blurb and "Why" list follow the
               pick from the hero, so "Preview" does not drop them. Nothing
               renders when neither was written. -->
          <section
            v-if="isMotw && (motwBlurb || motwHasReasons)"
            class="mb-4 rounded-lg border border-amber-300 dark:border-amber-700 border-l-4 border-l-amber-400 bg-amber-50 dark:bg-amber-950/40 px-3 sm:px-4 py-3 flex flex-col gap-2"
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
          <div
            v-if="
              match.match_status === 'scheduled' || match.match_status === 'tbd'
            "
            data-testid="match-preview-section"
          >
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
            />
          </div>

          <!-- Pre-match Lineup Section (scheduled matches, authorized users only) -->
          <div
            v-if="canManageLineup && match.match_status === 'scheduled'"
            class="mt-3"
            data-testid="lineup-section"
          >
            <button
              @click="toggleLineupSection"
              data-testid="lineup-toggle"
              class="w-full flex items-center gap-2 px-3 py-2 bg-slate-700 hover:bg-slate-600 text-white text-sm font-semibold rounded-lg transition-colors"
              :class="{ 'bg-slate-600': showLineupSection }"
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                class="w-4 h-4 transition-transform flex-shrink-0"
                :class="{ 'rotate-180': showLineupSection }"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M19 9l-7 7-7-7"
                />
              </svg>
              Starting Lineup
            </button>

            <div
              v-if="showLineupSection"
              class="mt-2 bg-slate-800 rounded-lg p-3"
            >
              <!-- No roster for either team -->
              <div
                v-if="rostersLoaded && !homeRoster.length && !awayRoster.length"
                class="text-slate-400 text-sm text-center py-4"
                data-testid="no-roster-message"
              >
                No roster available for either team. Add players to a team
                roster before setting lineups.
              </div>

              <!-- Loading state -->
              <div
                v-else-if="lineupDataLoading"
                class="text-slate-400 text-sm text-center py-4"
              >
                Loading lineups...
              </div>

              <!-- Team tabs + LineupManager -->
              <template v-else-if="rostersLoaded">
                <div class="flex gap-2 mb-3">
                  <button
                    @click="activeLineupTab = 'home'"
                    data-testid="lineup-tab-home"
                    class="flex-1 py-2 px-3 text-sm font-medium rounded-lg border-2 transition-colors truncate"
                    :class="
                      activeLineupTab === 'home'
                        ? 'border-brand-500 bg-brand-500/20 text-white'
                        : 'border-slate-600 text-slate-400 hover:border-slate-500'
                    "
                  >
                    {{ match.home_team_name }}
                  </button>
                  <button
                    @click="activeLineupTab = 'away'"
                    data-testid="lineup-tab-away"
                    class="flex-1 py-2 px-3 text-sm font-medium rounded-lg border-2 transition-colors truncate"
                    :class="
                      activeLineupTab === 'away'
                        ? 'border-brand-500 bg-brand-500/20 text-white'
                        : 'border-slate-600 text-slate-400 hover:border-slate-500'
                    "
                  >
                    {{ match.away_team_name }}
                  </button>
                </div>

                <!-- Home team tab -->
                <div v-if="activeLineupTab === 'home'">
                  <div
                    v-if="!homeRoster.length"
                    class="text-slate-400 text-sm text-center py-4"
                    data-testid="no-roster-home"
                  >
                    No roster available for {{ match.home_team_name }}.
                  </div>
                  <LineupManager
                    v-else
                    :team-id="match.home_team_id"
                    :team-name="match.home_team_name"
                    :roster="homeRoster"
                    :initial-lineup="homeLineup"
                    :saving="savingLineup"
                    :sport-type="sportType"
                    @save="handleSaveLineup(match.home_team_id, $event)"
                  />
                </div>

                <!-- Away team tab -->
                <div v-if="activeLineupTab === 'away'">
                  <div
                    v-if="!awayRoster.length"
                    class="text-slate-400 text-sm text-center py-4"
                    data-testid="no-roster-away"
                  >
                    No roster available for {{ match.away_team_name }}.
                  </div>
                  <LineupManager
                    v-else
                    :team-id="match.away_team_id"
                    :team-name="match.away_team_name"
                    :roster="awayRoster"
                    :initial-lineup="awayLineup"
                    :saving="savingLineup"
                    :sport-type="sportType"
                    @save="handleSaveLineup(match.away_team_id, $event)"
                  />
                </div>
              </template>
            </div>
          </div>
        </div>
        <!-- End right column -->
      </div>
      <!-- End flex row -->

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
import { useMatchLineup } from '../composables/useMatchLineup';
import LineupManager from './live/LineupManager.vue';
import PostMatchEditor from './PostMatchEditor.vue';
import MatchPreview from './MatchPreview.vue';
import IgShareModal from './IgShareModal.vue';
import MotwReasons from './MotwReasons.vue';
import { hasReasons } from '../utils/featuredReasons';
import { roundLabel } from '../utils/tournamentRounds';
import LiveScoringHint from './match/LiveScoringHint.vue';

export default {
  name: 'MatchDetailView',
  components: {
    LineupManager,
    PostMatchEditor,
    MatchPreview,
    IgShareModal,
    MotwReasons,
    LiveScoringHint,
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
    const kickoffClock = computed(() => {
      const iso = match.value?.scheduled_kickoff;
      if (!iso) return null;
      const d = new Date(iso);
      return Number.isNaN(d.getTime())
        ? null
        : d.toLocaleTimeString('en-US', {
            hour: 'numeric',
            minute: '2-digit',
            hour12: true,
          });
    });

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
        completed: 'bg-green-900/50 text-green-400 border border-green-700',
        scheduled: 'bg-brand-900/50 text-brand-400 border border-brand-700',
        postponed: 'bg-yellow-900/50 text-yellow-400 border border-yellow-700',
        cancelled: 'bg-red-900/50 text-red-400 border border-red-700',
        forfeit: 'bg-orange-900/50 text-orange-400 border border-orange-700',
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
        const canvas = await html2canvas(scoreboardRef.value, {
          backgroundColor: '#1e293b', // slate-800
          scale: 2, // Higher resolution
          logging: false,
          useCORS: true, // Enable CORS for cross-origin images (logos)
          allowTaint: false, // Don't taint canvas (safer)
        });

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

    // Permission: can the current user manage lineups for this match?
    const canManageLineup = computed(() => {
      if (!match.value) return false;
      if (!authStore.isAuthenticated.value) return false;
      if (authStore.isAdmin.value) return true;
      if (authStore.isClubManager.value) return true;
      if (authStore.isTeamManager.value) {
        const userTeamId = authStore.userTeamId.value;
        return (
          userTeamId === match.value.home_team_id ||
          userTeamId === match.value.away_team_id
        );
      }
      return false;
    });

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

    // Lineup UI state
    const showLineupSection = ref(true);
    const activeLineupTab = ref('home');
    const rostersLoaded = ref(false);
    const lineupDataLoading = ref(false);
    const savingLineup = ref(false);

    // Auto-load rosters once canManageLineup is known and section is open
    watch(canManageLineup, async canManage => {
      if (canManage && showLineupSection.value && !rostersLoaded.value) {
        lineupDataLoading.value = true;
        try {
          await Promise.all([fetchTeamRosters(), fetchLineups()]);
          rostersLoaded.value = true;
        } catch (err) {
          console.error('Failed to load lineups and rosters:', err);
        } finally {
          lineupDataLoading.value = false;
        }
      }
    });

    // Toggle lineup section and lazy-load rosters/lineups
    const toggleLineupSection = async () => {
      showLineupSection.value = !showLineupSection.value;

      if (showLineupSection.value && !rostersLoaded.value) {
        lineupDataLoading.value = true;
        try {
          await Promise.all([fetchTeamRosters(), fetchLineups()]);
          rostersLoaded.value = true;
        } catch (err) {
          console.error('Failed to load lineups and rosters:', err);
        } finally {
          lineupDataLoading.value = false;
        }
      }
    };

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

    return {
      motwHasReasons,
      hasResult,
      hasShootout,
      kickoffClock,
      kickoffDayLabel,
      loading,
      error,
      match,
      events,
      countdown,
      homeGoals,
      awayGoals,
      homeCards,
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
      showLineupSection,
      activeLineupTab,
      homeRoster,
      awayRoster,
      homeLineup,
      awayLineup,
      rostersLoaded,
      lineupDataLoading,
      savingLineup,
      toggleLineupSection,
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
