<template>
  <!-- Match detail modal: overlays the tournament page when a row or bracket
       cell is clicked. ModalOverlay owns the close affordances -- pinned
       button, Escape, backdrop -- plus scroll lock and focus handling. -->
  <ModalOverlay
    v-if="selectedMatchId"
    label="Match details"
    max-width="max-w-6xl"
    close-label="Close match details"
    @close="handleBackFromMatchDetail"
  >
    <MatchDetailView
      :matchId="selectedMatchId"
      back-label="Back to tournament"
      :auto-open-share="detailAutoShare"
      @back="handleBackFromMatchDetail"
    />
  </ModalOverlay>

  <div
    :class="
      viewMode === 'bracket' || viewMode === 'standings'
        ? 'max-w-7xl mx-auto'
        : '-mx-2 sm:mx-auto max-w-5xl'
    "
  >
    <!-- Loading -->
    <div v-if="loading" class="flex justify-center py-12">
      <div
        class="animate-spin rounded-full h-8 w-8 border-b-2 border-brand-600"
      ></div>
    </div>

    <!-- Error -->
    <div
      v-else-if="error"
      class="bg-red-50 border border-red-200 rounded-md p-4"
    >
      <p class="text-red-800">{{ error }}</p>
    </div>

    <template v-else>
      <!-- Season selector: always visible so the user can switch seasons even
           when the selected season has no tournaments. -->
      <div v-if="seasons.length > 0" class="mb-3 sm:mb-6 max-w-xs">
        <label
          for="tournament-season"
          class="block text-sm font-medium text-fg mb-1"
          >Season</label
        >
        <select
          id="tournament-season"
          v-model="selectedSeasonId"
          data-testid="tournament-season-select"
          class="block w-full px-3 py-2 border border-line bg-card text-fg rounded-md shadow-sm focus:outline-none focus:ring-brand-500 focus:border-brand-500 sm:text-sm"
        >
          <option v-for="season in seasons" :key="season.id" :value="season.id">
            {{ season.name }} ({{ formatSeasonDates(season) }})
          </option>
        </select>
      </div>

      <!-- No tournaments in the selected season -->
      <div
        v-if="tournaments.length === 0"
        class="text-center py-16 text-fg-muted"
      >
        <div class="text-5xl mb-4">🏆</div>
        <p class="text-lg font-medium text-fg">No tournaments this season</p>
        <p class="text-sm mt-1">
          Try another season, or check back soon for upcoming events.
        </p>
        <p
          v-if="indexNotice"
          class="text-sm mt-3"
          data-testid="tournament-index-notice"
        >
          {{ indexNotice }}
        </p>
      </div>

      <!-- Season index (SB-1767): one card per tournament. -->
      <TournamentIndex
        v-else-if="selectedId == null"
        :tournaments="tournaments"
        :notice="indexNotice"
        @open="openTournament"
      />

      <template v-else>
        <!-- Back to the index, and a compact switcher between this season's
             tournaments when there is more than one. -->
        <div class="mb-3 sm:mb-6 flex items-center gap-2 min-w-0">
          <button
            type="button"
            class="shrink-0 px-3 py-2 rounded-full text-sm font-medium text-brand-600 dark:text-brand-300 hover:text-brand-800 dark:hover:text-brand-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
            data-testid="tournament-back-to-index"
            @click="backToIndex"
          >
            ← All tournaments
          </button>
          <div
            v-if="tournaments.length > 1"
            class="flex gap-2 overflow-x-auto min-w-0 pb-1"
            data-testid="tournament-switcher"
          >
            <button
              v-for="t in tournaments"
              :key="t.id"
              type="button"
              @click="openTournament(t.id)"
              :aria-current="selectedId === t.id ? 'page' : undefined"
              :class="[
                'shrink-0 whitespace-nowrap px-4 py-2 rounded-full text-sm font-medium transition-colors',
                selectedId === t.id
                  ? 'bg-brand-600 text-white'
                  : 'bg-card border border-line text-fg hover:border-brand-400',
              ]"
            >
              {{ t.name }}
            </button>
          </div>
        </div>

        <!-- Tournament detail -->
        <div v-if="selected">
          <!-- Hero card: says where the tournament is in its own life before
               it says what is in it. -->
          <TournamentHeroCard
            :tournament="selected"
            :matches="selected.matches || []"
            :total-matches="isLargeTournament ? selected.match_count : null"
            :my-club-id="myClubId"
            :my-team-id="myTeamId"
            :stage-label="stageLabel"
            @select-match="viewMatch"
          >
            <template #actions>
              <!-- View toggle: List always shown; Bracket / Standings shown
                   based on match round shape. Neither is offered for a large
                   tournament: both are built from every match at once, which
                   a paged tournament never holds (SB-1749) — except Bracket,
                   which there loads one bracket at a time (SB-1986).
                   Conferences is offered only there: the server computes it
                   (SB-1971). -->
              <div
                v-if="
                  isLargeTournament || hasBracketRounds || hasStandingsRounds
                "
                class="flex sm:inline-flex w-full sm:w-auto rounded-md border border-line bg-card p-0.5 shrink-0"
                data-testid="tournament-view-toggle"
              >
                <button
                  type="button"
                  @click="setViewMode('list')"
                  :class="[
                    'flex-1 sm:flex-none px-3 py-2 sm:py-1 text-sm sm:text-xs font-medium rounded transition-colors',
                    viewMode === 'list'
                      ? 'bg-brand-600 text-white'
                      : 'text-fg-muted hover:text-fg',
                  ]"
                >
                  List
                </button>
                <button
                  v-if="isLargeTournament || hasBracketRounds"
                  type="button"
                  @click="setViewMode('bracket')"
                  :class="[
                    'flex-1 sm:flex-none px-3 py-2 sm:py-1 text-sm sm:text-xs font-medium rounded transition-colors',
                    viewMode === 'bracket'
                      ? 'bg-brand-600 text-white'
                      : 'text-fg-muted hover:text-fg',
                  ]"
                >
                  Bracket
                </button>
                <button
                  v-if="!isLargeTournament && hasStandingsRounds"
                  type="button"
                  @click="setViewMode('standings')"
                  :class="[
                    'flex-1 sm:flex-none px-3 py-2 sm:py-1 text-sm sm:text-xs font-medium rounded transition-colors',
                    viewMode === 'standings'
                      ? 'bg-brand-600 text-white'
                      : 'text-fg-muted hover:text-fg',
                  ]"
                >
                  Tables
                </button>
                <button
                  v-if="isLargeTournament"
                  type="button"
                  data-testid="view-conferences"
                  @click="setViewMode('conferences')"
                  :class="[
                    'flex-1 sm:flex-none px-3 py-2 sm:py-1 text-sm sm:text-xs font-medium rounded transition-colors',
                    viewMode === 'conferences'
                      ? 'bg-brand-600 text-white'
                      : 'text-fg-muted hover:text-fg',
                  ]"
                >
                  Conferences
                </button>
              </div>
            </template>
          </TournamentHeroCard>
          <!-- Follow your team (SB-1921): a selected team's Follow button,
               or a nudge to find yours. -->
          <TournamentFollowPrompt
            v-if="isLargeTournament && viewMode === 'list' && !matchesLoading"
            :tournament-id="selected.id"
            :team="teamMode ? selectedTeam : null"
            :age-group-id="teamMode ? teamAgeId : null"
            :age-name="teamMode ? teamAgeName : ''"
          />
          <!-- Large tournament: day strip and filters, pinned while the list
               scrolls (SB-1865). Compact on a phone — one row of days, the
               league toggle, then a Filters button, the active choices and
               the team search (SB-1870). A team's schedule swaps all of it
               for one clearable chip. -->
          <!-- Club Day (SB-1953): one club's day across every age and stage,
               in place of the filters and the list. -->
          <TournamentClubDay
            v-if="clubView && viewMode === 'list' && !matchesLoading"
            :tournament-id="selected.id"
            :location="selected.location || null"
            :club="clubView.club"
            :day="clubView.day"
            :days="filterDays"
            :today="tournamentToday"
            @close="onCloseClubDay"
            @update:day="onClubDay"
            @select-match="viewMatch"
          />
          <div
            v-if="
              isLargeTournament &&
              viewMode === 'list' &&
              !matchesLoading &&
              !clubView
            "
            class="sticky top-0 z-30 -mx-2 sm:-mx-4 px-2 sm:px-4 pt-1 pb-2 mb-3 bg-card border-b border-line shadow-[0_6px_12px_-10px_rgba(0,0,0,0.35)] space-y-1.5"
            data-testid="tournament-sticky-bar"
          >
            <div
              v-if="teamMode"
              class="flex flex-wrap items-center gap-2 min-w-0 pt-1"
            >
              <button
                type="button"
                class="max-sm:order-1 flex-1 sm:flex-initial min-w-0 inline-flex items-center gap-2 h-11 pl-1.5 pr-3 rounded-full bg-brand-600 text-white text-sm font-semibold focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-1"
                :aria-label="`Showing ${teamChipText}. Clear to go back`"
                data-testid="tournament-team-chip"
                @click="onClearTeam"
              >
                <ClubLogo
                  v-if="selectedTeam.logo_url"
                  :logo-url="selectedTeam.logo_url"
                  :name="selectedTeam.club_name || selectedTeam.name || ''"
                  size="xs"
                  class="bg-white rounded-full"
                />
                <span class="truncate"
                  ><span class="font-normal opacity-80">Showing</span>
                  {{ teamChipText }}</span
                >
                <span
                  aria-hidden="true"
                  class="ml-auto text-lg leading-none opacity-80"
                  >×</span
                >
              </button>
              <!-- A club with several ages: switch between them without
                   leaving the team (SB-1892). One age needs no switch. -->
              <div
                v-if="teamAges.length > 1"
                role="group"
                aria-label="Age group"
                class="order-3 sm:order-none basis-full sm:basis-auto flex gap-1 overflow-x-auto"
                data-testid="tournament-team-ages"
              >
                <button
                  v-for="ag in teamAges"
                  :key="ag.id"
                  type="button"
                  :aria-pressed="ag.id === teamAgeId ? 'true' : 'false'"
                  :class="[
                    'shrink-0 h-9 px-3 rounded-full text-sm font-semibold border focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500',
                    ag.id === teamAgeId
                      ? 'bg-brand-600 border-brand-600 text-white dark:bg-brand-500 dark:border-brand-500'
                      : 'bg-card border-line text-fg hover:border-brand-400',
                  ]"
                  data-testid="tournament-team-age"
                  @click="onTeamAge(ag.id)"
                >
                  {{ ag.name }}
                </button>
              </div>
              <!-- Every team of this club on one day (SB-1953). -->
              <button
                v-if="selectedTeamClub"
                type="button"
                class="max-sm:order-4 shrink-0 h-11 sm:h-9 px-3 rounded-full border border-line bg-card text-sm font-semibold text-fg hover:border-brand-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
                data-testid="tournament-club-day-open"
                @click="onOpenClubDay(selectedTeamClub)"
              >
                All {{ selectedTeamClub.name }} teams by day
              </button>
              <!-- This team at this age, to Instagram Stories (SB-2019). -->
              <InstagramDayPost
                class="max-sm:order-4"
                :tournament-id="selected.id"
                :team-id="Number(selectedTeam.team_id) || null"
                :age-group-id="Number(teamAgeId) || null"
              />
              <!-- On a phone: beside the team chip, on its line (SB-2044). -->
              <TournamentTeamSearch
                class="max-sm:order-2 shrink-0 sm:ml-auto"
                :tournament-id="selected.id"
                @select="onTeam"
              />
            </div>
            <template v-else>
              <TournamentDayStrip
                v-if="showDayStrip"
                :days="filterDays"
                :selected="selectedDay"
                :today="tournamentToday"
                @update:day="onDay"
              />
              <div
                class="flex flex-wrap items-center gap-x-2 gap-y-1.5 min-w-0"
              >
                <TournamentLeagueToggle
                  class="order-1"
                  :leagues="filterLeagues"
                  :selected="selectedLeague"
                  :all-count="leagueAllCount"
                  @update:league="onLeague"
                />
                <TournamentFilters
                  class="order-2 sm:order-3 flex-1 sm:basis-full"
                  :age-groups="filterAgeGroups"
                  :selected-age-group-id="viewedAgeGroupId"
                  :groups="filterGroups"
                  :selected-group="selectedGroupKey"
                  :selected-group-stage="selectedGroupStage"
                  :conferences="filterConferences"
                  :selected-conference-id="selectedConferenceId"
                  :unplaced="filterUnplaced"
                  :selected-league="selectedLeague"
                  :stages="filterStages"
                  :selected-stage="selectedStage"
                  :unstaged-count="filterUnstagedCount"
                  :day-mode="dayMode"
                  @update:age-group="onAge"
                  @update:group="onGroup"
                  @update:conference="onConference"
                  @update:stage="onStage"
                />
                <TournamentTeamSearch
                  class="order-3 sm:order-2 shrink-0 sm:ml-auto"
                  :tournament-id="selected.id"
                  @select="onTeam"
                />
              </div>
            </template>
          </div>
          <!-- Tournament Match of the Day (SB-1560): the pick for the day
               being viewed — the day chip, else today (SB-1929), for the
               age group being viewed (SB-1750). All Ages stacks one banner
               per age group. No pick renders nothing. Not on the Bracket or
               Conferences views (SB-2000): the stack pushed them off screen,
               and the bracket marks the pick on its own card. -->
          <TournamentMotdBanner
            v-for="entry in motdBannersShown ? viewedMotds : []"
            :key="entry.key"
            :pick="entry.pick"
            :live-match="entry.liveMatch"
            :day-label="motdDayLabel"
            @select-match="viewMatch"
            :can-share="isSignedIn"
            @share="shareMatch"
          />
          <!-- Match loading: the shape of what is coming, only while it is. -->
          <div
            v-if="matchesLoading"
            class="grid gap-2 lg:grid-cols-2"
            aria-busy="true"
            aria-label="Loading matches"
          >
            <div
              v-for="n in 4"
              :key="n"
              class="h-[104px] rounded-xl border border-line bg-surface-alt/60 animate-pulse"
            ></div>
          </div>

          <template
            v-else-if="selected.matches && viewMode === 'list' && !clubView"
          >
            <!-- Age group filter -->
            <div
              v-if="!isLargeTournament && availableAgeGroups.length > 1"
              class="mb-4 flex flex-wrap gap-2"
            >
              <button
                @click="ageGroupFilter = null"
                :class="[
                  'px-3 py-1.5 rounded-full text-sm font-medium transition-colors',
                  ageGroupFilter === null
                    ? 'bg-brand-600 text-white'
                    : 'bg-card border border-line text-fg hover:border-brand-400',
                ]"
              >
                All Ages
              </button>
              <button
                v-for="ag in availableAgeGroups"
                :key="ag.id"
                @click="ageGroupFilter = ag.id"
                :class="[
                  'px-3 py-1.5 rounded-full text-sm font-medium transition-colors',
                  ageGroupFilter === ag.id
                    ? 'bg-brand-600 text-white'
                    : 'bg-card border border-line text-fg hover:border-brand-400',
                ]"
              >
                {{ ag.name }}
              </button>
            </div>

            <!-- Team filter: only earns its row once the list is long enough
                 to need filtering. The match count lives in the hero card. -->
            <div
              v-if="showTeamFilter"
              class="mb-4 flex flex-wrap items-center gap-3"
            >
              <input
                v-model="teamFilter"
                type="text"
                placeholder="Filter by team…"
                class="px-3 py-2 bg-card border border-line rounded-md text-sm text-fg focus:outline-none focus:ring-2 focus:ring-brand-500 w-full sm:w-48"
              />
              <span class="text-sm text-fg-muted"
                >{{ filteredMatches.length }} match{{
                  filteredMatches.length !== 1 ? 'es' : ''
                }}</span
              >
              <button
                v-if="teamFilter || ageGroupFilter"
                @click="
                  teamFilter = '';
                  ageGroupFilter = null;
                "
                class="text-sm text-brand-600 dark:text-brand-300 hover:text-brand-800 dark:hover:text-brand-200"
              >
                clear all
              </button>
            </div>
            <!-- Age filter is on but the team input is hidden: still offer a
                 way back to the unfiltered list. -->
            <div v-else-if="ageGroupFilter" class="mb-4">
              <button
                @click="ageGroupFilter = null"
                class="text-sm text-brand-600 dark:text-brand-300 hover:text-brand-800 dark:hover:text-brand-200"
              >
                clear filter
              </button>
            </div>

            <!-- Large tournament: the page for the current filters is on its
                 way, failed, or is genuinely empty. Empty is said in words —
                 a spinner would promise matches that are not coming. -->
            <template v-if="isLargeTournament">
              <div
                v-if="pageLoading"
                class="grid gap-2 lg:grid-cols-2"
                aria-busy="true"
                aria-label="Loading matches"
                data-testid="tournament-page-loading"
              >
                <div
                  v-for="n in 6"
                  :key="n"
                  class="h-[104px] rounded-xl border border-line bg-surface-alt/60 animate-pulse"
                ></div>
              </div>
              <div
                v-else-if="pageError && selected.matches.length === 0"
                class="text-center py-10 text-fg-muted"
                data-testid="tournament-page-error"
              >
                {{ pageError }}
                <button
                  type="button"
                  class="ml-1 text-brand-600 dark:text-brand-300 hover:text-brand-800 dark:hover:text-brand-200"
                  @click="reloadPage"
                >
                  Try again
                </button>
              </div>
              <div
                v-else-if="selected.matches.length === 0"
                class="text-center py-10 px-4 rounded-xl border border-dashed border-line"
                data-testid="tournament-page-empty-state"
              >
                <p class="text-fg-muted" data-testid="tournament-page-empty">
                  {{ largeEmptyText }}
                </p>
                <div
                  v-if="emptyActions.length > 0"
                  class="mt-3 flex flex-wrap justify-center gap-2"
                >
                  <button
                    v-for="action in emptyActions"
                    :key="action.key"
                    type="button"
                    class="h-11 px-4 rounded-full border border-line bg-card text-sm font-medium text-brand-600 dark:text-brand-300 hover:border-brand-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
                    :data-testid="`tournament-empty-${action.key}`"
                    @click="action.run"
                  >
                    {{ action.label }}
                  </button>
                </div>
              </div>
            </template>
            <!-- No matches -->
            <div
              v-else-if="selected.matches.length === 0"
              class="text-center py-10 text-fg-muted"
            >
              No matches entered yet.
            </div>
            <!-- Matches exist, but the current filter hides all of them. This
                 is a filter result, not an empty tournament — say so. -->
            <div
              v-else-if="filteredMatches.length === 0"
              class="text-center py-10 text-fg-muted"
            >
              No matches match this filter.
            </div>

            <!-- One day of a large tournament (SB-1865): the day's matches
                 under kickoff time-slot headers, in venue time. -->
            <template v-if="dayMode && !pageLoading">
              <div
                v-if="selected.matches.length > 0"
                class="flex items-baseline justify-between gap-3 mb-2 px-0.5"
                data-testid="tournament-day-heading"
              >
                <h3 class="text-sm font-bold text-fg">
                  {{ selectedDayLong }}
                  <span
                    v-if="relativeDay(selectedDay)"
                    class="text-accent-600 dark:text-accent-400"
                    >· {{ relativeDay(selectedDay) }}</span
                  >
                </h3>
                <span class="flex items-center gap-2 shrink-0">
                  <span
                    v-if="zoneLabel"
                    class="text-xs text-fg-muted"
                    data-testid="tournament-zone-note"
                    >Times {{ zoneLabel }}</span
                  >
                  <!-- A conference's day, to the Story (SB-2102): once age
                       group, stage and conference are all chosen. -->
                  <ConferenceDayPost
                    v-if="
                      viewedAgeGroupId &&
                      selectedStage &&
                      selectedConferenceId != null
                    "
                    :tournament-id="selected.id"
                    :age-group-id="Number(viewedAgeGroupId)"
                    :stage="selectedStage"
                    :conference-id="Number(selectedConferenceId)"
                    :date="selectedDay"
                  />
                </span>
              </div>
              <section
                v-for="slot in timeSlots"
                :key="slot.key"
                class="mb-4"
                :aria-label="
                  slot.label
                    ? `Kick-off ${slot.label}`
                    : 'Kick-off time to be decided'
                "
                data-testid="tournament-time-slot"
              >
                <div class="flex items-center gap-3 mb-2 px-0.5">
                  <span
                    class="text-xs font-bold uppercase tracking-wider text-fg tabular-nums"
                    data-testid="tournament-time-slot-label"
                    >{{ slot.label || 'Time TBD' }}</span
                  >
                  <span class="flex-1 h-px bg-line"></span>
                  <!-- Every match here shares one tag: said once, here. -->
                  <TournamentChip
                    v-if="slot.sharedGroup"
                    variant="group"
                    class="shrink-0 max-w-[45%] truncate"
                    data-testid="tournament-time-slot-group"
                    >{{ slot.sharedGroup }}</TournamentChip
                  >
                  <span class="text-xs text-fg-muted tabular-nums shrink-0">
                    {{ slot.matches.length }}
                    {{ slot.matches.length === 1 ? 'match' : 'matches' }}
                  </span>
                </div>
                <div class="grid gap-2 lg:grid-cols-2">
                  <TournamentMatchRow
                    v-for="match in slot.matches"
                    :key="match.id"
                    :match="match"
                    :show-kickoff="false"
                    :time-zone="venueZone"
                    :show-age-chip="false"
                    :show-round-chip="isKnockoutRound(match)"
                    :show-group-chip="!slot.sharedGroup"
                    :my-club-id="myClubId"
                    :my-team-id="myTeamId"
                    :can-edit="canEditMatchRow(match)"
                    :saving="savingMatchId === match.id"
                    :save-error="saveErrorMatchId === match.id ? saveError : ''"
                    :is-motd="motdMatchIds.includes(match.id)"
                    @select="viewMatch"
                    @save="saveScore"
                  />
                </div>
              </section>
            </template>

            <!-- One team's whole tournament (SB-1870): every day it plays,
                 under day headers, kickoffs in venue time. -->
            <template v-if="teamMode && !pageLoading">
              <div
                v-if="selected.matches.length > 0"
                class="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 mb-2 px-0.5"
                data-testid="tournament-team-heading"
              >
                <h3 class="text-sm font-bold text-fg min-w-0">
                  {{ teamChipText }} schedule
                </h3>
                <span
                  v-if="zoneLabel"
                  class="text-xs text-fg-muted shrink-0"
                  data-testid="tournament-zone-note"
                  >Times {{ zoneLabel }}</span
                >
              </div>
              <section
                v-for="day in teamDays"
                :key="day.date ?? 'undated'"
                class="mb-4"
                :aria-label="day.date ? formatDayBand(day.date) : 'Date TBD'"
                data-testid="tournament-team-day"
              >
                <div class="flex items-center gap-3 px-0.5 pb-1.5">
                  <span
                    class="text-sm font-bold text-fg uppercase tracking-wide"
                    data-testid="tournament-team-day-label"
                  >
                    {{ formatDayBand(day.date) }}
                    <span
                      v-if="relativeDay(day.date)"
                      class="text-accent-600 dark:text-accent-400"
                      >· {{ relativeDay(day.date) }}</span
                    >
                  </span>
                  <span class="flex-1 h-px bg-line"></span>
                  <span class="text-xs text-fg-muted tabular-nums shrink-0">
                    {{ day.matches.length }}
                    {{ day.matches.length === 1 ? 'match' : 'matches' }}
                  </span>
                </div>
                <div class="grid gap-2 lg:grid-cols-2">
                  <TournamentMatchRow
                    v-for="match in day.matches"
                    :key="match.id"
                    :match="match"
                    :time-zone="venueZone"
                    :show-age-chip="false"
                    :show-round-chip="isKnockoutRound(match)"
                    :show-group-chip="true"
                    :my-club-id="myClubId"
                    :my-team-id="myTeamId"
                    :can-edit="canEditMatchRow(match)"
                    :saving="savingMatchId === match.id"
                    :save-error="saveErrorMatchId === match.id ? saveError : ''"
                    :is-motd="motdMatchIds.includes(match.id)"
                    @select="viewMatch"
                    @save="saveScore"
                  />
                </div>
              </section>
            </template>

            <!-- Group stage / Showcase / Knockout / Placement finals /
                 Consolation / Matches, each grouped by day. -->
            <div
              v-for="section in dayMode || teamMode ? [] : listSections"
              :key="section.key"
              class="mb-6"
              data-testid="tournament-section"
            >
              <h3
                class="text-xs font-semibold text-fg-muted uppercase tracking-wider mb-2"
              >
                <!-- Phones get the short round label (SB-1875); the full
                     heading stays for screen readers. -->
                <span
                  data-testid="tournament-section-title"
                  :class="section.shortTitle ? 'sr-only sm:not-sr-only' : ''"
                  >{{ section.title }}</span
                >
                <span
                  v-if="section.shortTitle"
                  class="sm:hidden"
                  aria-hidden="true"
                  >{{ section.shortTitle }}</span
                >
              </h3>

              <div
                v-for="day in section.days"
                :key="`${section.key}-${day.date ?? 'undated'}`"
                class="mb-3 last:mb-0"
              >
                <!-- Day band: carries the date once for the whole day, and
                     says "Today" / "Tomorrow" when that is more useful than
                     a weekday. -->
                <div
                  class="flex items-center gap-3 px-0.5 pb-1.5"
                  data-testid="tournament-day-band"
                >
                  <span
                    class="text-sm font-bold text-fg uppercase tracking-wide"
                  >
                    {{ formatDayBand(day.date) }}
                    <span
                      v-if="relativeDay(day.date)"
                      class="text-accent-600 dark:text-accent-400"
                      >· {{ relativeDay(day.date) }}</span
                    >
                  </span>
                  <span class="flex-1 h-px bg-line"></span>
                  <span class="text-xs text-fg-muted tabular-nums shrink-0">
                    {{ day.matches.length }}
                    {{ day.matches.length === 1 ? 'match' : 'matches' }}
                  </span>
                </div>

                <div class="grid gap-2 lg:grid-cols-2">
                  <TournamentMatchRow
                    v-for="match in day.matches"
                    :key="match.id"
                    :match="match"
                    :show-age-chip="showAgeChip"
                    :show-round-chip="section.showRoundChip"
                    :show-group-chip="section.showGroupChip"
                    :my-club-id="myClubId"
                    :my-team-id="myTeamId"
                    :can-edit="canEditMatchRow(match)"
                    :saving="savingMatchId === match.id"
                    :save-error="saveErrorMatchId === match.id ? saveError : ''"
                    :is-motd="motdMatchIds.includes(match.id)"
                    @select="viewMatch"
                    @save="saveScore"
                  />
                </div>
              </div>
            </div>

            <!-- Large tournament: how much of the filtered list is on screen,
                 and the next page. No count is shown until the server has
                 given one. -->
            <div
              v-if="isLargeTournament && selected.matches.length > 0"
              class="mt-2 mb-6 flex flex-wrap items-center justify-center gap-3 text-sm text-fg-muted"
              data-testid="tournament-page-footer"
            >
              <span v-if="filteredTotal != null" data-testid="tournament-shown">
                Showing {{ selected.matches.length }} of {{ filteredTotal }}
                {{ filteredTotal === 1 ? 'match' : 'matches' }}
              </span>
              <span v-if="pageError" data-testid="tournament-more-error">{{
                pageError
              }}</span>
              <button
                v-if="hasMoreMatches"
                type="button"
                :disabled="loadingMore"
                data-testid="tournament-load-more"
                class="px-4 py-1.5 rounded-full text-sm font-medium bg-card border border-line text-fg hover:border-brand-400 disabled:opacity-50"
                @click="loadMore"
              >
                {{ loadingMore ? 'Loading…' : 'Load more' }}
              </button>
            </div>
          </template>
          <!-- ── Bracket view ── -->
          <!-- ── Large tournament: one bracket at a time (SB-1986) ── -->
          <TournamentLargeBracket
            v-else-if="isLargeTournament && viewMode === 'bracket'"
            :key="`bracket-${selected.id}`"
            :tournament-id="selected.id"
            :age-groups="filterAgeGroups || []"
            :initial-age-group-id="viewedAgeGroupId"
            :my-team-id="myTeamId"
            :motd-match-ids="motdMatchIds"
            :tournament-name="selected.name"
            @select-match="viewMatch"
          />
          <template v-else-if="selected.matches && viewMode === 'bracket'">
            <!-- Selectors: age group + bracket group -->
            <div
              class="mb-5 flex flex-col sm:flex-row sm:items-center sm:flex-wrap gap-3"
            >
              <div
                v-if="bracketAgeGroups.length > 0"
                class="flex flex-wrap items-center gap-2"
              >
                <span
                  class="text-xs font-semibold text-fg-muted uppercase tracking-wider mr-1"
                  >Age</span
                >
                <button
                  v-for="ag in bracketAgeGroups"
                  :key="`bag-${ag.id}`"
                  @click="bracketAgeGroupId = ag.id"
                  :class="[
                    'px-3 py-1.5 rounded-full text-sm font-medium transition-colors',
                    bracketAgeGroupId === ag.id
                      ? 'bg-indigo-600 text-white'
                      : 'bg-card border border-line text-fg hover:border-indigo-400',
                  ]"
                >
                  {{ ag.name }}
                </button>
              </div>
              <div
                v-if="bracketGroups.length > 1"
                class="flex flex-wrap items-center gap-2"
              >
                <span
                  class="text-xs font-semibold text-fg-muted uppercase tracking-wider mr-1"
                  >Bracket</span
                >
                <button
                  v-for="g in bracketGroups"
                  :key="`bg-${g}`"
                  @click="bracketGroup = g"
                  :class="[
                    'px-3 py-1.5 rounded-full text-sm font-medium transition-colors',
                    bracketGroup === g
                      ? 'bg-brand-600 text-white'
                      : 'bg-card border border-line text-fg hover:border-brand-400',
                  ]"
                >
                  {{ g }}
                </button>
              </div>

              <!-- Follow this bracket: push at fulltime for every match in
                 (tournament + group + age group). Two-state toggle. -->
              <button
                v-if="canFollowBracket"
                type="button"
                @click="toggleBracketFollow"
                data-testid="bracket-follow-toggle"
                :class="[
                  'sm:ml-auto inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-sm font-medium transition-colors',
                  isBracketFollowed
                    ? 'bg-green-600 text-white hover:bg-green-700'
                    : 'bg-card border border-line text-fg hover:border-brand-400',
                ]"
              >
                <span v-if="isBracketFollowed">✓ Following — Unfollow</span>
                <span v-else>🔔 Follow this bracket</span>
              </button>
              <span
                v-else-if="bracketNeedsPush"
                class="sm:ml-auto text-xs text-fg-muted"
                data-testid="bracket-follow-push-hint"
              >
                🔔 Enable notifications in your profile to follow this bracket.
              </span>
            </div>

            <TournamentBracket
              :matches="bracketMatches"
              :motd-match-ids="motdMatchIds"
              @match-click="viewMatch"
            />
          </template>

          <!-- ── Standings view ── -->
          <template v-else-if="selected.matches && viewMode === 'standings'">
            <!-- Selectors: age group + tournament group, reused pattern from Bracket -->
            <div
              class="mb-5 flex flex-col sm:flex-row sm:items-center sm:flex-wrap gap-3"
            >
              <div
                v-if="standingsAgeGroups.length > 1"
                class="flex flex-wrap items-center gap-2"
              >
                <span
                  class="text-xs font-semibold text-fg-muted uppercase tracking-wider mr-1"
                  >Age</span
                >
                <button
                  v-for="ag in standingsAgeGroups"
                  :key="`sag-${ag.id}`"
                  @click="standingsAgeGroupId = ag.id"
                  :class="[
                    'px-3 py-1.5 rounded-full text-sm font-medium transition-colors',
                    standingsAgeGroupId === ag.id
                      ? 'bg-indigo-600 text-white'
                      : 'bg-card border border-line text-fg hover:border-indigo-400',
                  ]"
                >
                  {{ ag.name }}
                </button>
              </div>
              <div
                v-if="standingsGroups.length > 1"
                class="flex flex-wrap items-center gap-2"
              >
                <span
                  class="text-xs font-semibold text-fg-muted uppercase tracking-wider mr-1"
                  >Bracket</span
                >
                <button
                  v-for="g in standingsGroups"
                  :key="`sg-${g}`"
                  @click="standingsGroup = g"
                  :class="[
                    'px-3 py-1.5 rounded-full text-sm font-medium transition-colors',
                    standingsGroup === g
                      ? 'bg-brand-600 text-white'
                      : 'bg-card border border-line text-fg hover:border-brand-400',
                  ]"
                >
                  {{ g }}
                </button>
              </div>

              <!-- Follow this bracket: group-stage pools (e.g. NAC 'Bracket A')
                 render here. Push at fulltime for every match in the selected
                 tournament + group + age. Two-state toggle. -->
              <button
                v-if="canFollowStandingsBracket"
                type="button"
                @click="toggleStandingsBracketFollow"
                data-testid="standings-bracket-follow-toggle"
                :class="[
                  'sm:ml-auto inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-sm font-medium transition-colors',
                  isStandingsBracketFollowed
                    ? 'bg-green-600 text-white hover:bg-green-700'
                    : 'bg-card border border-line text-fg hover:border-brand-400',
                ]"
              >
                <span v-if="isStandingsBracketFollowed"
                  >✓ Following — Unfollow</span
                >
                <span v-else>🔔 Follow this bracket</span>
              </button>
              <span
                v-else-if="standingsNeedsPush"
                class="sm:ml-auto text-xs text-fg-muted"
                data-testid="standings-bracket-follow-push-hint"
              >
                🔔 Enable notifications in your profile to follow this bracket.
              </span>
            </div>

            <TournamentStandings :matches="standingsMatches" />
          </template>

          <!-- ── Conferences view (SB-1971) ── -->
          <TournamentConferenceStandings
            v-else-if="viewMode === 'conferences'"
            :key="selected.id"
            :tournament-id="selected.id"
            :age-groups="filterAgeGroups || []"
            :initial-age-group-id="viewedAgeGroupId"
            :initial-league="selectedLeague"
            :my-team-id="myTeamId"
            :initial-conference-id="
              selectedConferenceId != null ? Number(selectedConferenceId) : null
            "
          />
        </div>
      </template>
    </template>
  </div>
</template>

<script>
import { ref, computed, onMounted, onUnmounted, unref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useAuthStore } from '@/stores/auth';
import { useFilterMemory } from '@/composables/useFilterMemory';
import { getApiBaseUrl } from '../config/api';
import TournamentBracket from './TournamentBracket.vue';
import TournamentStandings from './TournamentStandings.vue';
import TournamentConferenceStandings from './TournamentConferenceStandings.vue';
import TournamentLargeBracket from './TournamentLargeBracket.vue';
import MatchDetailView from './MatchDetailView.vue';
import ModalOverlay from './ui/ModalOverlay.vue';
import TournamentHeroCard from './TournamentHeroCard.vue';
import TournamentMatchRow from './TournamentMatchRow.vue';
import TournamentMotdBanner from './TournamentMotdBanner.vue';
import TournamentFilters from './TournamentFilters.vue';
import TournamentDayStrip from './TournamentDayStrip.vue';
import TournamentChip from './ui/TournamentChip.vue';
import TournamentIndex from './TournamentIndex.vue';
import TournamentLeagueToggle from './TournamentLeagueToggle.vue';
import TournamentTeamSearch from './TournamentTeamSearch.vue';
import TournamentClubDay from './TournamentClubDay.vue';
import InstagramDayPost from './InstagramDayPost.vue';
import ConferenceDayPost from './ConferenceDayPost.vue';
import { clubFromTeam } from '@/utils/clubDay';
import TournamentFollowPrompt from './TournamentFollowPrompt.vue';
import ClubLogo from './shared/ClubLogo.vue';
import { parseTournamentPath, tournamentPath } from '../utils/tournamentRoute';
import { useLiveRowSync } from '@/composables/useLiveRowSync';
import { useBracketFollows } from '../composables/useBracketFollows';
import { usePushNotifications } from '../composables/usePushNotifications';
import {
  isLargeTournament as isLargeSummary,
  useTournamentMatches,
} from '../composables/useTournamentMatches';
import {
  compareByStatus,
  groupMatchesByDay,
  localDateKey,
  relativeDayLabel,
} from '../utils/tournamentStatus';
import { canEditMatch } from '../utils/matchPermissions';
import {
  conferenceDisplayName,
  findGroupOption,
  formatDayLong,
  groupDisplayLabel,
  groupByTimeSlot,
  hasTournamentView,
  leagueBadge,
  readTournamentQuery,
  rememberedTournamentView,
  tournamentQueryString,
  tournamentViewToRemember,
  venueTimeZone,
  zoneAbbreviation,
} from '../utils/tournamentDays';
import {
  pickAgeGroupId,
  picksForView,
  pickStage,
} from '../utils/tournamentMotd';
import {
  BRACKET_ROUNDS,
  KNOCKOUT_ROUNDS,
  KNOCKOUT_ROUND_ORDER,
} from '../utils/tournamentRounds';
import {
  STAGE_ROUNDS,
  STAGE_ROUND_SECTIONS,
  buildStageSections,
  competitionSections,
  roundRank,
} from '../utils/tournamentStages';

// Past this many matches the list is long enough that a team filter earns its
// row. Below it the input is larger than the thing it filters.
const TEAM_FILTER_THRESHOLD = 8;

export default {
  name: 'TournamentMatchCenter',
  components: {
    TournamentClubDay,
    InstagramDayPost,
    ConferenceDayPost,
    TournamentBracket,
    TournamentStandings,
    TournamentConferenceStandings,
    TournamentLargeBracket,
    MatchDetailView,
    ModalOverlay,
    TournamentHeroCard,
    TournamentMatchRow,
    TournamentMotdBanner,
    TournamentFilters,
    TournamentDayStrip,
    TournamentChip,
    TournamentIndex,
    TournamentLeagueToggle,
    TournamentTeamSearch,
    TournamentFollowPrompt,
    ClubLogo,
  },
  setup() {
    const authStore = useAuthStore();
    // The last view this viewer picked on a tournament page (SB-1905): this
    // browser's copy and, signed in, the account's, like Table and Matches.
    const viewMemory = useFilterMemory(
      'tournament',
      () => authStore.state?.profile?.id ?? authStore.state?.user?.id ?? null
    );
    const bracketFollows = useBracketFollows();
    const { isEnabled: pushEnabled } = usePushNotifications();

    const tournaments = ref([]);
    const loading = ref(true);
    const error = ref(null);

    // ── season selector ──
    // Tournaments are scoped to a season; the view defaults to the newest
    // season and lets the user switch back to prior seasons (same idiom as
    // the Table / Matches tabs).
    const seasons = ref([]);
    const selectedSeasonId = ref(null);

    // How the matches are fetched — one detail call, or paged and filtered
    // by the server for a large tournament — lives in the composable
    // (SB-1749). `selected` is its tournament: the header plus whichever
    // matches are loaded.
    const tournamentMatches = useTournamentMatches();
    const selectedId = ref(null);
    const selected = tournamentMatches.tournament;
    const matchesLoading = ref(false);
    const isLargeTournament = tournamentMatches.isLarge;

    const teamFilter = ref('');
    // SB-1953: { club, day } while one club's day is open, else null.
    const clubView = ref(null);
    const ageGroupFilter = ref(null);

    // ── view mode + bracket / standings selectors ──
    const viewMode = ref('list'); // 'list' | 'bracket' | 'standings'
    const bracketAgeGroupId = ref(null);
    const bracketGroup = ref(null);
    const standingsAgeGroupId = ref(null);
    const standingsGroup = ref(null);

    // ── inline match detail (preview) navigation ──
    // When set, MatchDetailView replaces the tournament page (same pattern
    // as MatchesView). Back button clears it.
    const selectedMatchId = ref(null);
    // Set when the MOTD banner's share opened the match (SB-1930), so the
    // share modal is already up, as from the MOTW strip.
    const detailAutoShare = ref(false);
    const isSignedIn = computed(() => !!unref(authStore.isAuthenticated));
    const viewMatch = match => {
      detailAutoShare.value = false;
      selectedMatchId.value = match.id;
    };
    const shareMatch = match => {
      detailAutoShare.value = true;
      selectedMatchId.value = match.id;
    };
    const handleBackFromMatchDetail = () => {
      detailAutoShare.value = false;
      selectedMatchId.value = null;
    };

    // ── helpers ──

    // Day-band heading: "Sat 29 Aug". The relative label ("Today" /
    // "Tomorrow") is rendered beside it, not instead of it — a parent still
    // wants the date they can put in a calendar.
    const formatDayBand = d => {
      if (!d) return 'Date TBD';
      return new Date(String(d).slice(0, 10) + 'T00:00:00').toLocaleDateString(
        'en-US',
        { weekday: 'short', day: 'numeric', month: 'short' }
      );
    };

    const relativeDay = d => relativeDayLabel(d);

    // ── data ──

    const formatSeasonDates = season => {
      if (!season?.start_date || !season?.end_date) return '';
      const startYear = new Date(season.start_date).getFullYear();
      const endYear = new Date(season.end_date).getFullYear();
      return `${startYear}-${endYear}`;
    };

    const fetchSeasons = async () => {
      try {
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/seasons`,
          { method: 'GET' }
        );
        // Newest first, so seasons[0] is the fallback default.
        const sorted = (data || []).sort(
          (a, b) => new Date(b.start_date) - new Date(a.start_date)
        );
        seasons.value = sorted;
        // Default to the admin-set current season, else newest.
        const current = sorted.find(s => s.is_current) || sorted[0];
        if (current && selectedSeasonId.value == null) {
          selectedSeasonId.value = current.id;
        }
      } catch (err) {
        // Seasons are a secondary filter; a failure here should not blank the
        // whole view. Fall back to the unfiltered tournament list (no season
        // selector) rather than surfacing a page-level error.
        console.error('Error fetching seasons:', err);
      }
    };

    // ── URLs (SB-1767) ──
    // `/tournaments` is the season index, `/tournaments/<id>` one tournament.
    // App.vue decides that a path opens this tab; this component decides
    // index vs detail. Nothing here ever writes the page title or a preview
    // tag: the title stays "Missing Table" whatever is open.
    const indexNotice = ref(null);
    // Async work outlives the component (tab switched, signed out) and must
    // not write the address bar or fetch for a page nobody is on.
    let isUnmounted = false;
    // Bumped by every navigation: card, switcher, "All tournaments", back /
    // forward, season change. A continuation that finds it moved belongs to
    // a navigation the visitor has already left, and does nothing.
    let navSeq = 0;
    // Bumped by every list fetch; only the latest one owns `loading` and
    // `tournaments`.
    let listSeq = 0;
    // The visitor asked for the index, so a one-tournament season is not
    // opened for them again until the season changes or the tab is re-entered.
    let indexRequested = false;
    // The open tournament was pushed on top of the index: "All tournaments"
    // is then a history.back(), so the back button and the link agree.
    let pushedFromIndex = false;
    // The season was set to follow a link into another season, not by the
    // selector, so its watcher must not fetch or reset the URL.
    let seasonSetByLink = false;

    // The address is the router's (SB-2170). This component still decides
    // index vs detail and the view, and writes them through the router.
    const route = useRoute();
    const router = useRouter();
    const currentRoute = () =>
      route.name === 'match-center' ? parseTournamentPath(route.path) : null;
    // The query of the address, as `?a=b` ('' for none), for
    // readTournamentQuery.
    const currentSearch = () => {
      const full = route.fullPath;
      const at = full.indexOf('?');
      if (at === -1) return '';
      const hash = full.indexOf('#', at);
      return full.slice(at, hash === -1 ? undefined : hash);
    };
    // Resolves once the router has moved, so what follows reads the new
    // address. While one of ours is in flight the route watcher below
    // ignores the change: this component already shows it.
    //
    // Ours run one after another: a router navigation started while another
    // is pending cancels it, and a view change is a push then a replace. A
    // `path` may be a function, asked only when its turn comes (null: write
    // nothing), so it reads the address the previous one left.
    let ownNavigations = 0;
    let navQueue = Promise.resolve();
    const navigate = async (method, path) => {
      const target = typeof path === 'function' ? path() : path;
      if (isUnmounted || target == null) return;
      try {
        await (method === 'pushState'
          ? router.push(target)
          : router.replace(target));
      } catch (err) {
        console.error('Error updating the address bar:', err);
      }
    };
    const writeHistory = (method, path) => {
      if (isUnmounted) return Promise.resolve();
      ownNavigations += 1;
      navQueue = navQueue
        .then(() => navigate(method, path))
        .finally(() => {
          ownNavigations -= 1;
        });
      return navQueue;
    };
    // Any other change of address inside the tab — Back / Forward, or a link
    // to another tournament or day — is followed. A path outside the tab is
    // App.vue's: it switches tabs, and this unmounts.
    watch(
      () => route.fullPath,
      () => {
        if (ownNavigations > 0 || isUnmounted) return;
        onPopState();
      }
    );

    const fetchTournamentList = async seasonId => {
      const url = new URL(`${getApiBaseUrl()}/api/tournaments`);
      if (seasonId != null) url.searchParams.set('season_id', seasonId);
      const data = await authStore.apiRequest(url.toString(), {
        method: 'GET',
      });
      // Live first, then what is about to start, then the rest of the
      // calendar, then what is finished — the index reads in that order.
      return (data || []).slice().sort((a, b) => compareByStatus(a, b));
    };

    const showIndex = () => {
      selectedId.value = null;
      selected.value = null;
      motdPicks.value = [];
      viewMode.value = 'list';
      pushedFromIndex = false;
    };

    // No id asked for: the index, except that a season with exactly one
    // tournament opens it — replacing the URL, so back does not land on an
    // index that would only open it again.
    const openDefault = async () => {
      if (tournaments.value.length === 1 && !indexRequested) {
        const id = tournaments.value[0].id;
        // Replaced, not pushed: there is no index behind it to go back to.
        pushedFromIndex = false;
        writeHistory('replaceState', tournamentPath(id));
        await selectTournament(id);
      } else {
        showIndex();
      }
    };

    // An id from the URL. It must be opened from its row in a tournament
    // list — `match_count` there picks small or large mode — so an id in
    // another season is looked up in the unfiltered list, never through the
    // detail endpoint.
    const openFromLink = async (id, seq) => {
      if (
        !tournaments.value.some(t => t.id === id) &&
        selectedSeasonId.value != null
      ) {
        const all = await fetchTournamentList(null);
        if (isUnmounted || seq !== navSeq) return;
        const row = all.find(t => t.id === id);
        if (row && row.season_id != null) {
          if (row.season_id !== selectedSeasonId.value) {
            seasonSetByLink = true;
            selectedSeasonId.value = row.season_id;
          }
          tournaments.value = all.filter(t => t.season_id === row.season_id);
        }
      }
      if (tournaments.value.some(t => t.id === id)) {
        await selectTournament(id);
        return;
      }
      // Unknown, inactive or hidden from this viewer: the same words for
      // each, so a link never confirms that a tournament exists.
      indexNotice.value = "That tournament isn't available.";
      showIndex();
      writeHistory('replaceState', tournamentPath());
    };

    // `wantedId`: an id from the URL, opened once the list can say where it
    // is. Without one the season's default applies.
    const fetchTournaments = async (wantedId = null) => {
      const seq = navSeq;
      const fetchId = ++listSeq;
      const current = () => !isUnmounted && fetchId === listSeq;
      try {
        loading.value = true;
        error.value = null;
        const list = await fetchTournamentList(selectedSeasonId.value);
        if (!current()) return;
        tournaments.value = list;
        // A navigation since this fetch began has already chosen the view.
        if (seq !== navSeq) return;
        if (wantedId != null) {
          await openFromLink(wantedId, seq);
        } else {
          await openDefault();
        }
      } catch (err) {
        if (current()) error.value = err.message;
      } finally {
        if (current()) loading.value = false;
      }
    };

    // A card or a switcher chip. Pushed, so back returns to where it was
    // opened from.
    const openTournament = async id => {
      if (id === selectedId.value) return;
      navSeq += 1;
      const fromIndex = selectedId.value == null;
      writeHistory('pushState', tournamentPath(id));
      pushedFromIndex = fromIndex;
      indexNotice.value = null;
      await selectTournament(id);
    };

    const backToIndex = () => {
      navSeq += 1;
      indexRequested = true;
      indexNotice.value = null;
      if (pushedFromIndex) {
        // Back to the index entry; the route watcher then shows it (again).
        router.back();
      } else {
        writeHistory('pushState', tournamentPath());
      }
      showIndex();
    };

    // Back / forward between the index and a tournament. A path outside the
    // tab is App.vue's to handle: it switches tabs, and this unmounts.
    function onPopState() {
      const route = currentRoute();
      if (!route) return;
      navSeq += 1;
      indexNotice.value = null;
      pushedFromIndex = false;
      if (route.kind === 'index') {
        indexRequested = true;
        showIndex();
        return;
      }
      if (route.id === selectedId.value) {
        // Same tournament, another day, filter or view: put that back.
        viewMode.value = linkedViewMode() ?? 'list';
        const view = readTournamentQuery(currentSearch());
        if (view.clubId) {
          const club =
            clubView.value?.club?.id === view.clubId
              ? clubView.value.club
              : { id: view.clubId, name: '', logo_url: null };
          clubView.value = { club, day: view.day || clubDayDefault() };
          return;
        }
        clubView.value = null;
        tournamentMatches
          .applyView(view)
          .then(() => syncViewUrl('replaceState'))
          .catch(err => console.error('Error restoring the view:', err));
        return;
      }
      if (tournaments.value.some(t => t.id === route.id)) {
        selectTournament(route.id);
      } else {
        fetchTournaments(route.id);
      }
    }

    // ── Tournament Match of the Day (SB-1560) ──
    // Picks are decoration on top of the schedule: a failed fetch leaves the
    // page as it would be with no picks, never on an error path.
    const motdPicks = ref([]);
    // The day the banner follows (SB-1929): the open day chip. No chip — a
    // tournament without days, or one team's every day — is null, and the
    // banner falls back to the viewer's today.
    const motdViewedDay = computed(() =>
      tournamentMatches.teamMode.value
        ? null
        : (tournamentMatches.selectedDay.value ?? null)
    );
    const motdDay = computed(() => motdViewedDay.value ?? localDateKey());
    const motdDayLabel = computed(
      () => relativeDay(motdDay.value) || formatDayBand(motdDay.value)
    );
    // With a day open, only that day's picks are asked for, so the row chips
    // are that day's too. Without one, every pick, as before.
    const fetchMotd = async id => {
      if (isUnmounted) return;
      const day = motdViewedDay.value;
      const url = new URL(`${getApiBaseUrl()}/api/tournaments/${id}/motd`);
      if (day) url.searchParams.set('date', day);
      try {
        const data = await authStore.apiRequest(url.toString(), {
          method: 'GET',
        });
        // A late answer for a tournament or day the visitor has already left.
        if (
          isUnmounted ||
          selectedId.value !== id ||
          motdViewedDay.value !== day
        ) {
          return;
        }
        motdPicks.value = Array.isArray(data?.picks) ? data.picks : [];
      } catch (err) {
        console.error('Error fetching match of the day:', err);
      }
    };
    // The viewed day's picks (SB-1929) for the age group on screen (SB-1750)
    // and, when a Stage chip is selected, that stage (SB-1927): never another
    // age group's or stage's. With no chip, one banner per stage picked; All
    // Ages shows every pick for the day. `stage=none` is the matches with no
    // round, whose picks carry stage ''.
    // `liveMatch`: the tournament payload's copy is kept current by realtime;
    // the pick's embedded match is a snapshot from when it loaded, and all
    // there is when the match is not on the loaded page.
    const viewedMotdStage = computed(() => {
      const stage = tournamentMatches.selectedStage?.value ?? null;
      return stage === 'none' ? '' : stage;
    });
    const viewedMotds = computed(() =>
      picksForView(motdPicks.value, {
        day: motdDay.value,
        ageGroupId: viewedAgeGroupId.value,
        stage: viewedMotdStage.value,
      }).map((pick, i) => {
        const id = pick.match?.id;
        return {
          key: `${pickAgeGroupId(pick) ?? 'none'}-${pickStage(pick)}-${id ?? i}`,
          pick,
          liveMatch:
            id == null
              ? null
              : (selected.value?.matches ?? []).find(m => m.id === id) || null,
        };
      })
    );
    const motdBannersShown = computed(
      () =>
        !clubView.value &&
        viewMode.value !== 'bracket' &&
        viewMode.value !== 'conferences'
    );
    const motdMatchIds = computed(() =>
      motdPicks.value.map(p => p.match?.id).filter(id => id != null)
    );
    // Another day opened: ask for that day's picks.
    watch(motdViewedDay, () => {
      if (selectedId.value != null) fetchMotd(selectedId.value);
    });

    const selectTournament = async id => {
      if (isUnmounted) return;
      selectedId.value = id;
      motdPicks.value = [];
      fetchMotd(id);
      matchesLoading.value = true;
      teamFilter.value = '';
      ageGroupFilter.value = null;
      // The row from the tournament list carries the exact match_count the
      // scale switch reads, and is the header of a large tournament.
      const summary = tournaments.value.find(t => t.id === id) ?? { id };
      // A large tournament has no bracket or standings view to stay on.
      if (isLargeSummary(summary)) viewMode.value = 'list';
      // A link to this tournament may name a day and filters (SB-1865).
      // One that names none opens on what this viewer last picked here
      // (SB-1905); a link that names a view always wins.
      const route = currentRoute();
      const linked = route?.kind === 'detail' && route.id === id;
      let wanted = linked ? readTournamentQuery(currentSearch()) : {};
      // `?view=` (SB-2170): which of List / Bracket / Tables / Conferences.
      const wantedView = linked ? linkedViewMode() : null;
      if (!hasTournamentView(wanted)) {
        wanted = rememberedTournamentView(viewMemory.load(), id);
      }
      // A `?club=` link opens that club's day (SB-1953); the list underneath
      // loads its own day so closing the club view lands somewhere sensible.
      const wantedClub = wanted?.clubId ?? null;
      clubView.value = null;
      try {
        await tournamentMatches.load(
          summary,
          wantedClub ? { day: wanted.day } : wanted
        );
        if (wantedClub && selectedId.value === id) {
          clubView.value = {
            club: { id: wantedClub, name: '', logo_url: null },
            day: wanted.day || clubDayDefault(),
          };
        }
        // The linked view, if this tournament offers it.
        if (wantedView && selectedId.value === id && viewOffered(wantedView)) {
          viewMode.value = wantedView;
        }
        // The address bar says what actually opened, not what was asked.
        if (selectedId.value === id) syncViewUrl('replaceState');
      } catch (err) {
        error.value = err.message;
      } finally {
        matchesLoading.value = false;
      }
    };

    // A tournament page is often left open through a match — on a phone, on a
    // sideline. Realtime keeps live rows current, and a refetch when the tab
    // comes back covers whatever the socket missed (SB-909). Without this the
    // page shows the score it loaded with until someone reloads it.
    const selectedMatches = computed(() => selected.value?.matches ?? []);

    const refreshSelected = async () => {
      if (selectedId.value == null) return;
      fetchMotd(selectedId.value);
      try {
        await tournamentMatches.refresh();
      } catch (err) {
        // A background refresh that fails leaves what is on screen alone —
        // it is stale, not wrong, and blanking the page would be worse.
        console.error('Error refreshing tournament:', err);
      }
    };

    // ── filtered + sectioned matches ──

    const availableAgeGroups = computed(() => {
      const matches = selected.value?.matches ?? [];
      const seen = new Map();
      for (const m of matches) {
        if (m.age_group && !seen.has(m.age_group.id)) {
          seen.set(m.age_group.id, m.age_group);
        }
      }
      return [...seen.values()].sort((a, b) => a.name.localeCompare(b.name));
    });

    // The age group on screen, in either mode: the server-side selection of a
    // large tournament, the chip of a small one (null = All Ages). The
    // bracket and standings views of a small tournament each keep their own
    // age selection (SB-1750).
    const viewedAgeGroupId = computed(() => {
      if (isLargeTournament.value) {
        return tournamentMatches.selectedAgeGroupId.value;
      }
      if (viewMode.value === 'bracket') return bracketAgeGroupId.value;
      if (viewMode.value === 'standings') return standingsAgeGroupId.value;
      return ageGroupFilter.value;
    });

    // What an empty page of a large tournament says. An age group with no
    // matches is a real state, so it is named, not left spinning.
    const largeEmptyText = computed(() => {
      const age = tournamentMatches.ageGroups.value.find(
        ag => ag.id === tournamentMatches.selectedAgeGroupId.value
      );
      if (teamMode.value) {
        return `No ${teamChipText.value} matches in this tournament yet.`;
      }
      if (dayMode.value) {
        const day = formatDayLong(selectedDay.value);
        const conference = selectedConference.value;
        const group = tournamentMatches.selectedGroup.value;
        const who = [
          age?.name,
          conference ? null : tournamentMatches.selectedLeague.value,
          conferenceDisplayName(
            conference,
            tournamentMatches.conferences.value
          ),
          selectedStageRow.value?.label,
          group ? groupLabel(group) : null,
        ]
          .filter(Boolean)
          .join(' ');
        return `No ${who ? `${who} ` : ''}matches on ${day}.`;
      }
      // Narrowed but not to a day: say by what, so the way out is plain.
      const narrowedBy = [
        age?.name,
        selectedConference.value
          ? conferenceDisplayName(
              selectedConference.value,
              tournamentMatches.conferences.value
            )
          : tournamentMatches.selectedLeague.value,
        selectedStageRow.value?.label,
        tournamentMatches.selectedGroup.value
          ? groupLabel(tournamentMatches.selectedGroup.value)
          : null,
      ].filter(Boolean);
      if (narrowedBy.length > (age?.name ? 1 : 0)) {
        return `No ${narrowedBy.join(' ')} matches.`;
      }
      return age?.name
        ? `No ${age.name} matches entered yet.`
        : 'No matches entered yet.';
    });

    // Ways out of an empty list: drop the narrowing filter. Offered with or
    // without a day open.
    const emptyActions = computed(() => {
      if (teamMode.value) return [];
      const out = [];
      if (tournamentMatches.selectedLeague.value) {
        out.push({
          key: 'all-leagues',
          label: 'Show both leagues',
          run: () => onLeague(null),
        });
      }
      if (tournamentMatches.selectedConferenceId.value != null) {
        out.push({
          key: 'all-conferences',
          label: 'Show all conferences',
          run: () => onConference(null),
        });
      }
      if (tournamentMatches.selectedStage.value) {
        out.push({
          key: 'all-stages',
          label: 'Show all stages',
          run: () => onStage(null),
        });
      }
      if (tournamentMatches.selectedGroup.value) {
        out.push({
          key: 'all-groups',
          label: 'Show all groups',
          run: () => onGroup(null),
        });
      }
      return out;
    });

    // In a large tournament the server has already applied the filters, so
    // the loaded rows are the filtered rows.
    const filteredMatches = computed(() => {
      let matches = selected.value?.matches ?? [];
      if (ageGroupFilter.value !== null) {
        matches = matches.filter(m => m.age_group?.id === ageGroupFilter.value);
      }
      if (!teamFilter.value) return matches;
      const q = teamFilter.value.toLowerCase();
      return matches.filter(
        m =>
          m.home_team?.name?.toLowerCase().includes(q) ||
          m.away_team?.name?.toLowerCase().includes(q)
      );
    });

    // Sort key used across all three sections: ascending by match_date first,
    // then by scheduled_kickoff within the day, then by id as a stable
    // tiebreaker. Matches without a scheduled_kickoff still group correctly
    // because the date sort still applies; they fall to the bottom of the
    // day in id-order.
    const byKickoffAsc = (a, b) => {
      const da = a.match_date || '';
      const db = b.match_date || '';
      if (da !== db) return da < db ? -1 : 1;
      const ka = a.scheduled_kickoff || '';
      const kb = b.scheduled_kickoff || '';
      if (ka !== kb) return ka < kb ? -1 : 1;
      return (a.id || 0) - (b.id || 0);
    };

    // Competition stages (SB-1875) take their matches on every round, each
    // stage in sections by round and bracket; `rest` is what is left for the
    // round sections below — the group stage's pools, legacy stage labels,
    // the knockouts of a tournament whose groups name no competition.
    const stageSplit = computed(() =>
      competitionSections(filteredMatches.value.slice().sort(byKickoffAsc))
    );
    const restMatches = computed(() => stageSplit.value.rest);

    const groupStageMatches = computed(() =>
      restMatches.value.filter(m => m.tournament_round === 'group_stage')
    );

    // Knockout: round first (R32 → R16 → QF → SF → 3rd → Final), then
    // chronological within the round. This keeps the visual flow of the
    // tournament progression intact while still ordering within each round.
    const knockoutMatches = computed(() => {
      const order = KNOCKOUT_ROUND_ORDER;
      return restMatches.value
        .filter(m => KNOCKOUT_ROUNDS.has(m.tournament_round))
        .slice()
        .sort((a, b) => {
          const r =
            order.indexOf(a.tournament_round) -
            order.indexOf(b.tournament_round);
          return r !== 0 ? r : byKickoffAsc(a, b);
        });
    });

    // Showcase, placement finals and consolation: one section per stage
    // label within each round (SB-1749).
    const stageSections = round =>
      buildStageSections(
        restMatches.value,
        STAGE_ROUND_SECTIONS.find(s => s.round === round)
      ).map(section => ({
        ...section,
        showRoundChip: false,
        showGroupChip: false,
      }));

    const untaggedMatches = computed(() =>
      restMatches.value.filter(
        m =>
          !m.tournament_round ||
          (!KNOCKOUT_ROUNDS.has(m.tournament_round) &&
            !STAGE_ROUNDS.has(m.tournament_round) &&
            m.tournament_round !== 'group_stage')
      )
    );

    // "U9" before "U15": the number, not the string.
    const byAgeName = (a, b) =>
      (parseInt(String(a.name).replace(/\D/g, ''), 10) || 0) -
      (parseInt(String(b.name).replace(/\D/g, ''), 10) || 0);

    // ── days, conferences and the address bar (SB-1865) ──

    const selectedDay = tournamentMatches.selectedDay;
    const filterDays = computed(() => tournamentMatches.days.value ?? []);
    // A day is open: the list is that day's, under time-slot headers.
    const teamMode = tournamentMatches.teamMode;
    const selectedTeam = tournamentMatches.selectedTeam;
    const dayMode = computed(
      () => isLargeTournament.value && !!selectedDay.value && !teamMode.value
    );
    // The selected team's side, HG or AD (SB-2054): a club can bring a
    // Homegrown and two Academy teams named alike ("NEFC", "NEFC Academy",
    // "NEFC South"). From the search result, else from the team's own side of
    // its matches (a deep-linked team carries only its id). '' when unknown.
    const selectedTeamSide = computed(() => {
      const team = selectedTeam.value;
      if (!team) return '';
      const fromTeam = leagueBadge(team.league);
      if (fromTeam) return fromTeam;
      for (const m of selected.value?.matches ?? []) {
        for (const side of ['home', 'away']) {
          if (m[`${side}_team`]?.id === team.team_id) {
            const badge = leagueBadge(m[`${side}_team_league`]);
            if (badge) return badge;
          }
        }
      }
      return '';
    });
    // "IFA · AD · U15" — the team on screen, its side and the age it is
    // shown at.
    const teamChipText = computed(() => {
      const team = selectedTeam.value;
      if (!team) return '';
      const id = tournamentMatches.selectedAgeGroupId.value;
      const age =
        tournamentMatches.ageGroups.value.find(ag => ag.id === id)?.name ??
        (team.age_groups || []).find(ag => ag.id === id)?.name;
      return [team.name || 'Selected team', selectedTeamSide.value, age]
        .filter(Boolean)
        .join(' · ');
    });
    // The team's matches, in kickoff order, under one header per day.
    const teamDays = computed(() =>
      teamMode.value
        ? groupMatchesByDay(
            (selected.value?.matches ?? []).slice().sort(byKickoffAsc)
          )
        : []
    );
    const selectedStageRow = computed(
      () =>
        (tournamentMatches.stages.value || []).find(
          st => st.key === tournamentMatches.selectedStage.value
        ) ?? null
    );
    // A group as the Group control names it: "Group 17" inside the Showcase
    // stage, its stored key elsewhere (SB-1873).
    const groupLabel = key =>
      groupDisplayLabel(
        findGroupOption(
          tournamentMatches.groups.value,
          key,
          tournamentMatches.selectedGroupStage.value ??
            tournamentMatches.selectedStage.value
        ) ?? { key },
        tournamentMatches.selectedStage.value
      );
    // The All segment's count: the age's matches on the open day (or in
    // all), when the server counted them.
    const leagueAllCount = computed(() => {
      const age = tournamentMatches.ageGroups.value.find(
        ag => ag.id === tournamentMatches.selectedAgeGroupId.value
      );
      const n = dayMode.value ? age?.matches_on_date : age?.matches;
      return typeof n === 'number' ? n : null;
    });
    // One day needs no strip; its date is in the heading.
    const showDayStrip = computed(() => filterDays.value.length > 1);
    const tournamentToday = computed(
      () => tournamentMatches.venueToday.value ?? localDateKey()
    );
    const selectedConference = computed(
      () =>
        (tournamentMatches.conferences.value || []).find(
          c => c.id === tournamentMatches.selectedConferenceId.value
        ) ?? null
    );
    const selectedDayLong = computed(() => formatDayLong(selectedDay.value));

    // Kickoffs read in the venue's time, and say which zone that is.
    const venueZone = computed(() => venueTimeZone(selected.value));
    const zoneLabel = computed(() => {
      if (!venueZone.value) return '';
      const abbr = zoneAbbreviation(venueZone.value);
      const place = selected.value?.location;
      return place ? `local to ${place}${abbr ? ` (${abbr})` : ''}` : abbr;
    });
    // A tag every match in a slot shares rides on the slot header instead
    // of repeating on each card; a slot with mixed tags keeps them per card.
    const timeSlots = computed(() =>
      groupByTimeSlot(selected.value?.matches ?? [], venueZone.value).map(
        slot => {
          const tags = new Set(slot.matches.map(m => m.tournament_group));
          const [only] = tags;
          return {
            ...slot,
            sharedGroup: tags.size === 1 && only ? only : null,
          };
        }
      )
    );
    const isKnockoutRound = match =>
      KNOCKOUT_ROUNDS.has(match.tournament_round);

    // The open view as a URL:
    // `/tournaments/<id>?day=&age=&league=&conf=&stage=&group=`, or one
    // team's schedule, `?age=&team=`. Only a large tournament has a
    // server-side view to put there.
    // The stage of the picked group's option goes in the link only when the
    // link would not say it otherwise: the group is an option of more than
    // one stage, and it is not the selected stage's (SB-1875).
    const linkedGroupStage = () => {
      const key = tournamentMatches.selectedGroup.value;
      const stage = tournamentMatches.selectedGroupStage.value;
      if (!key || !stage || stage === tournamentMatches.selectedStage.value) {
        return null;
      }
      const options = (tournamentMatches.groups.value || []).filter(
        g => g.key === key
      );
      return options.length > 1 ? stage : null;
    };
    const viewPath = () => {
      if (selectedId.value == null) return null;
      let query = '';
      if (clubView.value) {
        query = tournamentQueryString({
          day: clubView.value.day,
          clubId: clubView.value.club.id,
        });
      } else if (isLargeTournament.value && teamMode.value) {
        query = tournamentQueryString({
          ageGroupId: tournamentMatches.selectedAgeGroupId.value,
          teamId: selectedTeam.value.team_id,
        });
      } else if (isLargeTournament.value) {
        query = tournamentQueryString({
          day: selectedDay.value,
          ageGroupId: tournamentMatches.selectedAgeGroupId.value,
          conferenceId: tournamentMatches.selectedConferenceId.value,
          group: tournamentMatches.selectedGroup.value,
          groupStage: linkedGroupStage(),
          league: tournamentMatches.selectedLeague.value,
          stage: tournamentMatches.selectedStage.value,
        });
      }
      // The view mode, when it is not the default List (SB-2170).
      if (viewMode.value !== 'list' && !clubView.value) {
        query += `${query ? '&' : '?'}view=${viewMode.value}`;
      }
      return `${tournamentPath(selectedId.value)}${query}`;
    };
    // Writes only while this tournament is the one in the address bar, and
    // only when the view actually differs from it.
    function syncViewUrl(method) {
      return writeHistory(method, () => {
        const here = currentRoute();
        if (here?.kind !== 'detail' || here.id !== selectedId.value) {
          return null;
        }
        const path = viewPath();
        if (!path) return null;
        return router.resolve(path).fullPath === route.fullPath ? null : path;
      });
    }

    // A visitor's change is a new history entry, so back undoes it. The
    // entry is rewritten once the server has had its say (a conference the
    // new age does not have is dropped, say).
    const changeView = async change => {
      const pending = change();
      syncViewUrl('pushState');
      try {
        await pending;
      } finally {
        syncViewUrl('replaceState');
        rememberView();
      }
    };
    // Only a viewer's own change is remembered, never a load: opening another
    // tournament must not overwrite what they picked on this one (SB-1905).
    function rememberView() {
      const path = viewPath();
      // A club's day is a link to share, not a view to reopen on (SB-1953).
      if (!path || !isLargeTournament.value || clubView.value) return;
      const at = path.indexOf('?');
      const view = readTournamentQuery(at === -1 ? '' : path.slice(at));
      viewMemory.save(tournamentViewToRemember(view, selectedId.value));
    }
    // ── View mode in the URL (SB-2170) ──
    // `?view=bracket|standings|conferences`; List is the default and is never
    // written. A view this tournament does not offer is ignored.
    const VIEW_MODES = ['list', 'bracket', 'standings', 'conferences'];
    function linkedViewMode() {
      const view = new URLSearchParams(currentSearch()).get('view');
      return VIEW_MODES.includes(view) ? view : null;
    }
    function viewOffered(mode) {
      if (mode === 'list') return true;
      if (mode === 'bracket') {
        return isLargeTournament.value || hasBracketRounds.value;
      }
      if (mode === 'standings') {
        return !isLargeTournament.value && hasStandingsRounds.value;
      }
      return mode === 'conferences' && isLargeTournament.value;
    }
    // A visitor's switch: a new history entry, so Back returns to the last.
    const setViewMode = mode => {
      if (viewMode.value === mode) return;
      viewMode.value = mode;
      syncViewUrl('pushState');
    };

    const onDay = day => changeView(() => tournamentMatches.setDay(day));
    const onAge = id => changeView(() => tournamentMatches.setAgeGroup(id));
    const onConference = id =>
      changeView(() => tournamentMatches.setConference(id));
    const onGroup = (key, option = null) =>
      changeView(() => tournamentMatches.setGroup(key, option));
    const onLeague = league =>
      changeView(() => tournamentMatches.setLeague(league));
    const onStage = key => changeView(() => tournamentMatches.setStage(key));
    const onTeam = (team, ageGroupId = null) =>
      changeView(() => tournamentMatches.selectTeam(team, ageGroupId));
    const onTeamAge = ageGroupId =>
      changeView(() => tournamentMatches.setTeamAge(ageGroupId));
    // The selected team's ages, youngest first, for the switch (SB-1892).
    const teamAges = computed(() =>
      [...(selectedTeam.value?.age_groups || [])].sort(byAgeName)
    );
    const teamAgeId = computed(
      () => tournamentMatches.selectedAgeGroupId.value
    );
    // The age the selected team is shown at, for the follow prompt.
    const teamAgeName = computed(() => {
      const id = teamAgeId.value;
      return (
        tournamentMatches.ageGroups.value.find(ag => ag.id === id)?.name ??
        (selectedTeam.value?.age_groups || []).find(ag => ag.id === id)?.name ??
        ''
      );
    });
    const onClearTeam = () => changeView(() => tournamentMatches.clearTeam());

    // ── Club Day (SB-1953) ──
    // One club's matches on one day, every age and stage. Opened from a
    // team's schedule or a `?club=&day=` link; its own fetch, so the list's
    // filters and paging are left as they were. `clubView` is declared with
    // the page state above.
    // The selected team's club: from the search result, else from a match
    // side (a deep-linked team carries only its id).
    const selectedTeamClub = computed(() => {
      const team = selectedTeam.value;
      if (!team) return null;
      const fromTeam = clubFromTeam(team);
      if (fromTeam) return fromTeam;
      for (const m of selected.value?.matches ?? []) {
        for (const side of ['home', 'away']) {
          const club = m[`${side}_team_club`];
          if (m[`${side}_team`]?.id === team.team_id && club?.id != null) {
            return { id: club.id, name: club.name, logo_url: club.logo_url };
          }
        }
      }
      return null;
    });
    // The day a club view opens on: the open day chip, else today when the
    // tournament plays then, else its first day.
    const clubDayDefault = () => {
      const days = filterDays.value.map(d => d.date);
      if (selectedDay.value) return selectedDay.value;
      if (days.includes(tournamentToday.value)) return tournamentToday.value;
      return days[0] || tournamentToday.value;
    };
    const onOpenClubDay = (club, day = null) => {
      clubView.value = { club, day: day || clubDayDefault() };
      syncViewUrl('pushState');
    };
    const onClubDay = day => {
      if (!clubView.value) return;
      clubView.value = { ...clubView.value, day };
      syncViewUrl('pushState');
    };
    const onCloseClubDay = () => {
      clubView.value = null;
      syncViewUrl('pushState');
    };

    // ── who is viewing ──
    // A parent follows a club across age groups, so club is the primary
    // identity and team is the fallback for accounts that only carry team_id.
    // Signed out, both are null and every highlight silently switches off.
    // `unref` rather than `.value`: the store exposes these as computed refs,
    // but a caller (or a test double) may hand over plain ids, and an account
    // with neither simply has none.
    const myClubId = computed(() => unref(authStore.userClubId) ?? null);
    const myTeamId = computed(() => unref(authStore.userTeamId) ?? null);

    // ── inline scoring ──
    // Scores arrive round by round during a tournament weekend, so the edit
    // affordance lives on the row itself rather than behind the Admin panel.
    // One row at a time is in flight; the id is what the row watches to know
    // its own write finished.
    const savingMatchId = ref(null);
    const saveErrorMatchId = ref(null);
    const saveError = ref('');

    const canEditMatchRow = match =>
      canEditMatch(match, {
        isAdmin: unref(authStore.isAdmin),
        isClubManager: unref(authStore.isClubManager),
        isTeamManager: unref(authStore.isTeamManager),
        clubId: myClubId.value,
        teamId: myTeamId.value,
      });

    const applyMatchUpdate = updated => {
      if (!selected.value?.matches || !updated?.id) return;
      const index = selected.value.matches.findIndex(m => m.id === updated.id);
      if (index === -1) return;
      // Keep the row's display fields (nested team + club objects) — the PATCH
      // response carries the match, not the tournament view's joins.
      selected.value.matches[index] = {
        ...selected.value.matches[index],
        home_score: updated.home_score,
        away_score: updated.away_score,
        home_penalty_score: updated.home_penalty_score,
        away_penalty_score: updated.away_penalty_score,
        match_status: updated.match_status ?? updated.status,
      };
      selected.value = {
        ...selected.value,
        matches: [...selected.value.matches],
      };
    };

    // Realtime UPDATEs land in the same merge the inline editor uses: the
    // payload carries raw `matches` columns, so the row's joined team and
    // age-group objects have to survive it (SB-909).
    useLiveRowSync(selectedMatches, applyMatchUpdate, {
      onReturn: refreshSelected,
    });

    const saveScore = async payload => {
      const match = payload?.match;
      if (!match) return;
      savingMatchId.value = match.id;
      saveErrorMatchId.value = null;
      saveError.value = '';

      const body = {
        home_score: payload.home_score,
        away_score: payload.away_score,
        // A score entered here is a result, not a plan. Anything already
        // beyond "scheduled" (live, forfeit) keeps the status it has.
        ...(match.match_status === 'scheduled' || match.match_status == null
          ? { match_status: 'completed' }
          : {}),
      };
      if (payload.home_penalty_score != null) {
        body.home_penalty_score = payload.home_penalty_score;
        body.away_penalty_score = payload.away_penalty_score;
      }

      try {
        const updated = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/matches/${match.id}`,
          { method: 'PATCH', body: JSON.stringify(body) }
        );
        applyMatchUpdate(updated ?? { id: match.id, ...body });
      } catch (err) {
        saveErrorMatchId.value = match.id;
        saveError.value = err?.message || 'Could not save the score.';
      } finally {
        savingMatchId.value = null;
      }
    };

    // The filter input is only worth its row once the list is long enough to
    // need it. Kept visible while a filter is active so it can be cleared.
    // Not offered for a large tournament: it would search only the rows
    // loaded so far and read as "this team is not here".
    const showTeamFilter = computed(
      () =>
        !isLargeTournament.value &&
        ((selected.value?.matches?.length ?? 0) > TEAM_FILTER_THRESHOLD ||
          !!teamFilter.value)
    );

    // The sections, each already sorted, then grouped into days. Empty
    // sections drop out so a tournament with no knockout stage shows no
    // "Knockout Rounds" heading over nothing.
    //
    // SB-1875: competition stages sit at the earliest round they play
    // (`rank`); the round sections keep their own order, each just after the
    // competitions of the round it starts at, so a tournament with no
    // competition reads exactly as before.
    const ROUND_SECTION_RANK = {
      group: roundRank('group_stage') + 0.5,
      showcase: roundRank('group_stage') + 0.6,
      knockout: roundRank('round_of_32') + 0.5,
      placement_final: roundRank('consolation') + 0.4,
      consolation: roundRank('consolation') + 0.5,
      untagged: Infinity,
    };
    const ranked = (rank, sections) => sections.map(s => ({ ...s, rank }));
    const listSections = computed(() =>
      [
        // A competition played on the showcase round sits with the
        // Showcase sections, where its rows were drawn before SB-1875.
        ...stageSplit.value.sections.map(s =>
          s.rank === roundRank('showcase')
            ? { ...s, rank: ROUND_SECTION_RANK.showcase }
            : s
        ),
        ...ranked(ROUND_SECTION_RANK.group, [
          {
            key: 'group',
            title: 'Group Stage',
            matches: groupStageMatches.value,
            showRoundChip: false,
            showGroupChip: true,
          },
        ]),
        ...ranked(ROUND_SECTION_RANK.showcase, stageSections('showcase')),
        ...ranked(ROUND_SECTION_RANK.knockout, [
          {
            key: 'knockout',
            title: 'Knockout Rounds',
            matches: knockoutMatches.value,
            showRoundChip: true,
            showGroupChip: true,
          },
        ]),
        ...ranked(
          ROUND_SECTION_RANK.placement_final,
          stageSections('placement_final')
        ),
        ...ranked(ROUND_SECTION_RANK.consolation, stageSections('consolation')),
        ...ranked(ROUND_SECTION_RANK.untagged, [
          {
            key: 'untagged',
            title: 'Matches',
            matches: untaggedMatches.value,
            showRoundChip: false,
            showGroupChip: false,
          },
        ]),
      ]
        // Stable: sections of one rank keep the order they were built in.
        .sort((a, b) => a.rank - b.rank)
        .filter(section => section.matches.length > 0)
        .map(section => ({
          ...section,
          days: groupMatchesByDay(section.matches),
        }))
    );

    // Which part of the tournament is actually happening, for the status
    // ribbon. Null when nothing is in flight — the ribbon then shows only the
    // tournament's own state rather than inventing a stage.
    const stageLabel = computed(() => {
      const matches = selected.value?.matches ?? [];
      if (matches.length === 0) return null;
      // 'live' is the stored status; 'in_progress' is an alias kept for older
      // payloads. Matching only the alias meant a tournament with a match
      // actually under way never counted as live (SB-910).
      const live = matches.filter(m =>
        ['live', 'in_progress'].includes(m.match_status)
      );
      const pool = live.length > 0 ? live : matches;
      const hasKnockout = pool.some(m =>
        KNOCKOUT_ROUNDS.has(m.tournament_round)
      );
      const hasGroup = pool.some(m => m.tournament_round === 'group_stage');
      if (hasKnockout && !hasGroup) return 'Knockout rounds';
      if (hasGroup && !hasKnockout) return 'Group stage';
      return null;
    });

    // True when the tournament has more than one age group represented in
    // its matches — drives whether each row should show the age-group chip.
    // For single-age tournaments (e.g. NAC = U14-only) the chip is pure
    // noise, since the tournament header already states the age group.
    const showAgeChip = computed(() => availableAgeGroups.value.length > 1);

    // ── bracket-mode computed state ──

    // True when the selected tournament has at least one match tagged with
    // a single-elimination bracket round (drives the List|Bracket toggle).
    const hasBracketRounds = computed(() => {
      const matches = selected.value?.matches ?? [];
      return matches.some(m => BRACKET_ROUNDS.has(m.tournament_round));
    });

    const bracketAgeGroups = computed(() => {
      const matches = selected.value?.matches ?? [];
      const seen = new Map();
      for (const m of matches) {
        if (m.age_group && BRACKET_ROUNDS.has(m.tournament_round)) {
          seen.set(m.age_group.id, m.age_group);
        }
      }
      return [...seen.values()].sort((a, b) => a.name.localeCompare(b.name));
    });

    const bracketGroups = computed(() => {
      const matches = selected.value?.matches ?? [];
      const groups = new Set();
      for (const m of matches) {
        if (
          BRACKET_ROUNDS.has(m.tournament_round) &&
          (bracketAgeGroupId.value == null ||
            m.age_group?.id === bracketAgeGroupId.value) &&
          m.tournament_group
        ) {
          groups.add(m.tournament_group);
        }
      }
      // Stable order: Championship first if present, then alphabetical.
      const arr = [...groups];
      arr.sort((a, b) => {
        if (a === 'Championship') return -1;
        if (b === 'Championship') return 1;
        return a.localeCompare(b);
      });
      return arr;
    });

    const bracketMatches = computed(() => {
      const matches = selected.value?.matches ?? [];
      return matches.filter(
        m =>
          BRACKET_ROUNDS.has(m.tournament_round) &&
          (bracketAgeGroupId.value == null ||
            m.age_group?.id === bracketAgeGroupId.value) &&
          (bracketGroup.value == null ||
            m.tournament_group === bracketGroup.value)
      );
    });

    // Seed defaults when a tournament loads or its match set changes.
    watch(
      () => selected.value?.matches,
      () => {
        if (!hasBracketRounds.value) return;
        if (
          bracketAgeGroupId.value == null &&
          bracketAgeGroups.value.length > 0
        ) {
          bracketAgeGroupId.value = bracketAgeGroups.value[0].id;
        }
        if (bracketGroup.value == null && bracketGroups.value.length > 0) {
          bracketGroup.value = bracketGroups.value[0];
        }
      },
      { immediate: true }
    );

    // If user changes age group and the prior bracket group isn't available
    // for the new age group, fall back to the first available.
    watch(bracketAgeGroupId, () => {
      if (
        bracketGroup.value != null &&
        !bracketGroups.value.includes(bracketGroup.value)
      ) {
        bracketGroup.value = bracketGroups.value[0] ?? null;
      }
    });

    // ── bracket follow toggle ──
    // A user can follow the currently-selected bracket (tournament + group +
    // age group) to get a push at fulltime for every match in it. Gated on
    // being signed in with push enabled, mirroring team-follow buttons.
    //
    // The same (tournament, group, age) tuple is selectable in two views:
    // the knockout Bracket view (bracketGroup/bracketAgeGroupId) and the
    // group-stage Standings view (standingsGroup/standingsAgeGroupId) — e.g.
    // NAC "Bracket A" is a group-stage pool that only renders in Standings.
    // So we expose a follow toggle in BOTH, built from one factory.
    const makeBracketFollow = (groupRef, ageRef) => {
      const can = computed(
        () =>
          authStore.isAuthenticated.value &&
          pushEnabled.value &&
          selectedId.value != null &&
          groupRef.value != null &&
          ageRef.value != null
      );
      const isFollowed = computed(() =>
        bracketFollows.isFollowing(
          selectedId.value,
          groupRef.value,
          ageRef.value
        )
      );
      const toggle = () => {
        if (!can.value) return;
        return bracketFollows.toggle(
          selectedId.value,
          groupRef.value,
          ageRef.value
        );
      };
      // A bracket is selected and the user is signed in, but push isn't on yet —
      // so `can` is false and the button is hidden. Surface a hint instead of
      // showing nothing, pointing them at the profile to enable notifications.
      const needsPush = computed(
        () =>
          authStore.isAuthenticated.value &&
          !pushEnabled.value &&
          selectedId.value != null &&
          groupRef.value != null &&
          ageRef.value != null
      );
      return { can, isFollowed, toggle, needsPush };
    };

    const bracketFollow = makeBracketFollow(bracketGroup, bracketAgeGroupId);
    const canFollowBracket = bracketFollow.can;
    const isBracketFollowed = bracketFollow.isFollowed;
    const toggleBracketFollow = bracketFollow.toggle;
    const bracketNeedsPush = bracketFollow.needsPush;

    const standingsFollow = makeBracketFollow(
      standingsGroup,
      standingsAgeGroupId
    );
    const canFollowStandingsBracket = standingsFollow.can;
    const isStandingsBracketFollowed = standingsFollow.isFollowed;
    const toggleStandingsBracketFollow = standingsFollow.toggle;
    const standingsNeedsPush = standingsFollow.needsPush;

    // ── standings-mode computed state ──
    // Same pattern as bracket-mode, but keyed off group_stage matches
    // grouped by `tournament_group` (e.g. 'U14 Boys Diamond Bracket A').

    const hasStandingsRounds = computed(() => {
      const matches = selected.value?.matches ?? [];
      return matches.some(
        m => m.tournament_round === 'group_stage' && m.tournament_group
      );
    });

    const standingsAgeGroups = computed(() => {
      const matches = selected.value?.matches ?? [];
      const seen = new Map();
      for (const m of matches) {
        if (
          m.age_group &&
          m.tournament_round === 'group_stage' &&
          m.tournament_group
        ) {
          seen.set(m.age_group.id, m.age_group);
        }
      }
      return [...seen.values()].sort((a, b) => a.name.localeCompare(b.name));
    });

    const standingsGroups = computed(() => {
      const matches = selected.value?.matches ?? [];
      const groups = new Set();
      for (const m of matches) {
        if (
          m.tournament_round === 'group_stage' &&
          m.tournament_group &&
          (standingsAgeGroupId.value == null ||
            m.age_group?.id === standingsAgeGroupId.value)
        ) {
          groups.add(m.tournament_group);
        }
      }
      return [...groups].sort((a, b) => a.localeCompare(b));
    });

    const standingsMatches = computed(() => {
      const matches = selected.value?.matches ?? [];
      return matches.filter(
        m =>
          m.tournament_round === 'group_stage' &&
          m.tournament_group &&
          (standingsAgeGroupId.value == null ||
            m.age_group?.id === standingsAgeGroupId.value) &&
          (standingsGroup.value == null ||
            m.tournament_group === standingsGroup.value)
      );
    });

    watch(
      () => selected.value?.matches,
      () => {
        if (!hasStandingsRounds.value) return;
        if (
          standingsAgeGroupId.value == null &&
          standingsAgeGroups.value.length > 0
        ) {
          standingsAgeGroupId.value = standingsAgeGroups.value[0].id;
        }
        if (standingsGroup.value == null && standingsGroups.value.length > 0) {
          standingsGroup.value = standingsGroups.value[0];
        }
      },
      { immediate: true }
    );

    watch(standingsAgeGroupId, () => {
      if (
        standingsGroup.value != null &&
        !standingsGroups.value.includes(standingsGroup.value)
      ) {
        standingsGroup.value = standingsGroups.value[0] ?? null;
      }
    });

    // Refetch tournaments whenever the season changes, and show that season's
    // index. The default season set on mount is skipped — onMounted fetches
    // for it, and a second fetch would race the id from the URL.
    watch(selectedSeasonId, (seasonId, previous) => {
      if (previous == null) return;
      if (seasonSetByLink) {
        seasonSetByLink = false;
        return;
      }
      navSeq += 1;
      indexRequested = false;
      indexNotice.value = null;
      writeHistory('replaceState', tournamentPath());
      fetchTournaments();
    });

    onMounted(async () => {
      const route = currentRoute();
      const wantedId = route?.kind === 'detail' ? route.id : null;
      if (!route) {
        // Entered from the tab bar: the address bar says where we are.
        writeHistory('replaceState', tournamentPath());
      }
      const mountSeq = navSeq;
      await fetchSeasons();
      if (isUnmounted) return;
      if (navSeq === mountSeq) {
        await fetchTournaments(wantedId);
      } else if (listSeq === 0) {
        // Back / forward to the index while seasons loaded: that season's
        // index, without the link that is no longer in the address bar.
        await fetchTournaments();
      }
      if (isUnmounted) return;
      bracketFollows.ensureLoaded();
    });

    // After this, nothing still in flight writes the address bar or fetches.
    // The tab's own address is the router's (SB-2168), so leaving the tab
    // needs no rewrite.
    onUnmounted(() => {
      isUnmounted = true;
    });

    return {
      canFollowBracket,
      isBracketFollowed,
      toggleBracketFollow,
      bracketNeedsPush,
      canFollowStandingsBracket,
      isStandingsBracketFollowed,
      toggleStandingsBracketFollow,
      standingsNeedsPush,
      tournaments,
      seasons,
      selectedSeasonId,
      formatSeasonDates,
      loading,
      error,
      selectedId,
      selected,
      matchesLoading,
      teamFilter,
      ageGroupFilter,
      availableAgeGroups,
      filteredMatches,
      groupStageMatches,
      knockoutMatches,
      untaggedMatches,
      formatDayBand,
      relativeDay,
      myClubId,
      myTeamId,
      canEditMatchRow,
      saveScore,
      savingMatchId,
      saveErrorMatchId,
      saveError,
      showTeamFilter,
      listSections,
      stageLabel,
      selectTournament,
      openTournament,
      backToIndex,
      indexNotice,
      isLargeTournament,
      viewedAgeGroupId,
      filterAgeGroups: tournamentMatches.ageGroups,
      filterGroups: tournamentMatches.groups,
      selectedGroupKey: tournamentMatches.selectedGroup,
      selectedGroupStage: tournamentMatches.selectedGroupStage,
      filteredTotal: tournamentMatches.total,
      hasMoreMatches: tournamentMatches.hasMore,
      pageLoading: tournamentMatches.pageLoading,
      loadingMore: tournamentMatches.loadingMore,
      pageError: tournamentMatches.pageError,
      largeEmptyText,
      setAgeGroup: tournamentMatches.setAgeGroup,
      setGroup: tournamentMatches.setGroup,
      onDay,
      onAge,
      onConference,
      onGroup,
      onLeague,
      onStage,
      onTeam,
      onTeamAge,
      teamAges,
      teamAgeId,
      onClearTeam,
      clubView,
      selectedTeamClub,
      onOpenClubDay,
      onClubDay,
      onCloseClubDay,
      teamMode,
      selectedTeam,
      teamAgeName,
      teamChipText,
      teamDays,
      leagueAllCount,
      filterLeagues: tournamentMatches.leagues,
      selectedLeague: tournamentMatches.selectedLeague,
      filterStages: tournamentMatches.stages,
      selectedStage: tournamentMatches.selectedStage,
      filterUnstagedCount: tournamentMatches.unstagedCount,
      emptyActions,
      selectedDay,
      selectedDayLong,
      filterDays,
      dayMode,
      showDayStrip,
      tournamentToday,
      filterConferences: tournamentMatches.conferences,
      selectedConferenceId: tournamentMatches.selectedConferenceId,
      filterUnplaced: tournamentMatches.unplaced,
      venueZone,
      zoneLabel,
      timeSlots,
      isKnockoutRound,
      loadMore: tournamentMatches.loadMore,
      reloadPage: tournamentMatches.reloadPage,
      viewedMotds,
      motdBannersShown,
      motdDayLabel,
      motdMatchIds,
      viewMode,
      setViewMode,
      hasBracketRounds,
      bracketAgeGroups,
      bracketAgeGroupId,
      bracketGroups,
      bracketGroup,
      bracketMatches,
      hasStandingsRounds,
      standingsAgeGroups,
      standingsAgeGroupId,
      standingsGroups,
      standingsGroup,
      standingsMatches,
      selectedMatchId,
      detailAutoShare,
      isSignedIn,
      viewMatch,
      shareMatch,
      handleBackFromMatchDetail,
      showAgeChip,
    };
  },
};
</script>
