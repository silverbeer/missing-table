<template>
  <div>
    <!-- Header -->
    <div class="flex justify-between items-center mb-6">
      <h3 class="text-lg font-semibold text-fg">Tournaments</h3>
      <button
        @click="openCreateTournament"
        class="bg-brand-600 hover:bg-brand-700 text-white px-4 py-2 rounded-md text-sm font-medium"
      >
        Add Tournament
      </button>
    </div>

    <!-- Loading -->
    <div v-if="loading" class="flex justify-center py-8">
      <div
        class="animate-spin rounded-full h-8 w-8 border-b-2 border-brand-600"
      ></div>
    </div>

    <!-- Error -->
    <div
      v-if="error"
      class="bg-red-50 border border-red-200 rounded-md p-4 mb-4"
    >
      <div class="text-red-800">{{ error }}</div>
    </div>

    <!-- Tournament list -->
    <div v-if="!loading" class="space-y-4">
      <div
        v-for="tournament in tournaments"
        :key="tournament.id"
        class="border border-line rounded-lg overflow-hidden"
      >
        <!-- Tournament row -->
        <div
          class="flex items-center justify-between p-4 bg-surface-alt hover:bg-line cursor-pointer"
          @click="toggleTournament(tournament)"
        >
          <div class="flex items-center gap-4">
            <div>
              <div class="flex items-center gap-2">
                <span class="font-medium text-fg">{{ tournament.name }}</span>
                <span
                  class="inline-flex items-center px-2 py-0.5 rounded-sm text-xs font-mono bg-yellow-50 text-yellow-700 border border-yellow-200 select-all"
                  :title="tournament.id"
                >
                  {{ tournament.id }}
                </span>
                <span
                  v-if="!tournament.is_active"
                  class="inline-flex items-center px-2 py-0.5 rounded-sm text-xs font-medium bg-surface-alt text-fg-muted"
                >
                  Inactive
                </span>
                <span
                  v-for="ag in tournament.age_groups || []"
                  :key="ag.id"
                  class="inline-flex items-center px-2 py-0.5 rounded-sm text-xs font-medium bg-brand-100 text-brand-700"
                >
                  {{ ag.name }}
                </span>
              </div>
              <div class="text-sm text-fg-muted mt-0.5">
                {{ formatDate(tournament.start_date) }}
                <span v-if="tournament.end_date">
                  – {{ formatDate(tournament.end_date) }}</span
                >
                <span v-if="tournament.location">
                  · {{ tournament.location }}</span
                >
              </div>
            </div>
          </div>
          <div class="flex items-center gap-3">
            <!-- A count that could not be loaded is absent, never 0. -->
            <span
              v-if="typeof tournament.match_count === 'number'"
              class="text-sm text-fg-muted"
            >
              {{ tournament.match_count }} match{{
                tournament.match_count !== 1 ? 'es' : ''
              }}
            </span>
            <span
              v-else
              class="text-sm text-fg-muted"
              title="Match count unavailable"
              >— matches</span
            >
            <button
              @click.stop="openEditTournament(tournament)"
              class="text-brand-600 dark:text-brand-300 hover:text-brand-900 text-sm"
            >
              Edit
            </button>
            <button
              @click.stop="deleteTournament(tournament)"
              class="text-red-600 hover:text-red-900 text-sm"
            >
              Delete
            </button>
            <span class="text-fg-muted text-sm">
              {{ selectedTournamentId === tournament.id ? '▲' : '▼' }}
            </span>
          </div>
        </div>

        <!-- Expanded: match list + add match -->
        <div v-if="selectedTournamentId === tournament.id" class="p-4">
          <!-- Loading matches -->
          <div v-if="matchesLoading" class="flex justify-center py-4">
            <div
              class="animate-spin rounded-full h-6 w-6 border-b-2 border-brand-600"
            ></div>
          </div>

          <template v-else>
            <!-- The detail response is one unpaged query, so a big tournament
                 arrives cut short. Say so rather than let the table pass for
                 the whole tournament (SB-1749). -->
            <p
              v-if="selectedMatchTotal > selectedMatches.length"
              class="mb-3 text-sm text-amber-700 dark:text-amber-400"
              data-testid="admin-matches-truncated"
            >
              Showing the first {{ selectedMatches.length }} of
              {{ selectedMatchTotal }} matches.
            </p>
            <!-- Matches table -->
            <div v-if="selectedMatches.length > 0" class="overflow-x-auto mb-4">
              <table class="min-w-full text-sm">
                <thead>
                  <tr class="border-b border-line">
                    <th
                      class="text-left py-2 pr-4 font-medium text-fg-muted text-xs uppercase"
                    >
                      Date
                    </th>
                    <th
                      class="text-left py-2 pr-4 font-medium text-fg-muted text-xs uppercase"
                    >
                      Round
                    </th>
                    <th
                      class="text-left py-2 pr-4 font-medium text-fg-muted text-xs uppercase"
                    >
                      Group
                    </th>
                    <th
                      class="text-left py-2 pr-4 font-medium text-fg-muted text-xs uppercase"
                    >
                      Home
                    </th>
                    <th
                      class="text-left py-2 pr-4 font-medium text-fg-muted text-xs uppercase"
                    >
                      Score
                    </th>
                    <th
                      class="text-left py-2 pr-4 font-medium text-fg-muted text-xs uppercase"
                    >
                      Away
                    </th>
                    <th
                      class="text-left py-2 pr-4 font-medium text-fg-muted text-xs uppercase"
                    >
                      Status
                    </th>
                    <th
                      class="text-right py-2 font-medium text-fg-muted text-xs uppercase"
                    >
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-line">
                  <tr v-for="match in selectedMatches" :key="match.id">
                    <td class="py-2 pr-4 text-fg">
                      {{ formatDate(match.match_date) }}
                    </td>
                    <td class="py-2 pr-4 text-fg-muted">
                      {{ formatRound(match.tournament_round) }}
                    </td>
                    <td class="py-2 pr-4 text-fg-muted">
                      {{ match.tournament_group || '—' }}
                    </td>
                    <td class="py-2 pr-4 font-medium text-fg">
                      {{ match.home_team?.name }}
                    </td>
                    <td class="py-2 pr-4 text-fg font-mono">
                      <span v-if="match.home_score != null">
                        {{ match.home_score }} – {{ match.away_score }}
                        <span
                          v-if="match.home_penalty_score != null"
                          class="text-xs text-fg-muted ml-1"
                        >
                          ({{ match.home_penalty_score }}–{{
                            match.away_penalty_score
                          }}
                          pens)
                        </span>
                      </span>
                      <span v-else class="text-fg-muted">vs</span>
                    </td>
                    <td class="py-2 pr-4 font-medium text-fg">
                      {{ match.away_team?.name }}
                    </td>
                    <td class="py-2 pr-4">
                      <span :class="statusClass(match.match_status)">
                        {{ match.match_status }}
                      </span>
                    </td>
                    <td class="py-2 text-right">
                      <button
                        @click="openEditMatch(match)"
                        class="text-brand-600 dark:text-brand-300 hover:text-brand-900 mr-3"
                      >
                        Edit
                      </button>
                      <button
                        @click="deleteMatch(match)"
                        class="text-red-600 hover:text-red-900"
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <p v-else class="text-fg-muted text-sm mb-4">No matches yet.</p>

            <button
              @click="openAddMatch(tournament)"
              class="bg-green-600 hover:bg-green-700 text-white px-3 py-1.5 rounded-md text-sm font-medium"
            >
              + Add Match
            </button>
          </template>
        </div>
      </div>

      <p
        v-if="!loading && tournaments.length === 0"
        class="text-fg-muted text-center py-8"
      >
        No tournaments yet. Click "Add Tournament" to create one.
      </p>
    </div>

    <!-- ===== Create / Edit Tournament Modal ===== -->
    <div
      v-if="showTournamentModal"
      class="modal-overlay"
      @click="closeTournamentModal"
    >
      <div class="modal-content" @click.stop>
        <div class="p-6">
          <h3 class="text-lg font-medium text-fg mb-4">
            {{ editingTournament ? 'Edit Tournament' : 'New Tournament' }}
          </h3>
          <form @submit.prevent="saveTournament">
            <!-- Name -->
            <div class="mb-4">
              <label class="block text-sm font-medium text-fg mb-1"
                >Name *</label
              >
              <input
                v-model="tForm.name"
                type="text"
                required
                class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                placeholder="e.g. 2026 Generation adidas Cup"
              />
            </div>

            <!-- Season -->
            <div class="mb-4">
              <label class="block text-sm font-medium text-fg mb-1"
                >Season *</label
              >
              <select
                v-model="tForm.season_id"
                required
                data-testid="tournament-form-season"
                class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
              >
                <option :value="null" disabled>Select a season</option>
                <option v-for="s in seasons" :key="s.id" :value="s.id">
                  {{ s.name }}
                </option>
              </select>
            </div>

            <!-- Dates -->
            <div class="grid grid-cols-2 gap-4 mb-4">
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Start Date *</label
                >
                <input
                  v-model="tForm.start_date"
                  type="date"
                  required
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                />
              </div>
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >End Date</label
                >
                <input
                  v-model="tForm.end_date"
                  type="date"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                />
              </div>
            </div>

            <!-- Location -->
            <div class="mb-4">
              <label class="block text-sm font-medium text-fg mb-1"
                >Location</label
              >
              <input
                v-model="tForm.location"
                type="text"
                class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                placeholder="e.g. IMG Academy, Bradenton FL"
              />
            </div>

            <!-- Age Groups (multi-select) -->
            <div class="mb-4">
              <label class="block text-sm font-medium text-fg mb-1"
                >Age Groups</label
              >
              <div class="flex flex-wrap gap-3">
                <label
                  v-for="ag in ageGroups"
                  :key="ag.id"
                  class="inline-flex items-center gap-1.5 cursor-pointer"
                >
                  <input
                    type="checkbox"
                    :value="ag.id"
                    v-model="tForm.age_group_ids"
                    class="rounded-sm border-line text-brand-600 focus:ring-brand-500"
                  />
                  <span class="text-sm text-fg">{{ ag.name }}</span>
                </label>
              </div>
            </div>

            <!-- Description -->
            <div class="mb-4">
              <label class="block text-sm font-medium text-fg mb-1"
                >Description</label
              >
              <textarea
                v-model="tForm.description"
                rows="2"
                class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                placeholder="Optional notes about format, teams, etc."
              ></textarea>
            </div>

            <!-- Announcements (SB-1797, SB-1973): a list; the page shows one
                 of them, picked on each page load. -->
            <div class="mb-4" data-testid="tournament-announcements">
              <div class="flex items-baseline justify-between gap-2 mb-1">
                <span
                  id="tournament-announcement-label"
                  class="block text-sm font-medium text-fg"
                  >Announcements</span
                >
                <span class="text-xs text-fg-muted"
                  >{{ tForm.announcements.length }}/{{
                    ANNOUNCEMENT_MAX_LINES
                  }}</span
                >
              </div>
              <div
                v-for="(_, idx) in tForm.announcements"
                :key="idx"
                class="flex items-center gap-2 mb-2"
              >
                <input
                  :id="idx === 0 ? 'tournament-announcement' : undefined"
                  v-model="tForm.announcements[idx]"
                  type="text"
                  :maxlength="ANNOUNCEMENT_MAX"
                  class="flex-1 min-w-0 px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  :placeholder="
                    idx === 0 ? 'e.g. Every MLS NEXT Fest match scored' : ''
                  "
                  :aria-label="`Announcement ${idx + 1}`"
                  aria-describedby="tournament-announcement-help"
                  data-testid="tournament-announcement-input"
                />
                <span
                  class="w-14 shrink-0 text-right text-xs text-fg-muted tabular-nums"
                  data-testid="tournament-announcement-count"
                  >{{ (tForm.announcements[idx] || '').length }}/{{
                    ANNOUNCEMENT_MAX
                  }}</span
                >
                <button
                  type="button"
                  class="shrink-0 h-9 w-9 rounded-md border border-line text-fg-muted hover:text-red-600 hover:border-red-400 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-brand-500"
                  :aria-label="`Remove announcement ${idx + 1}`"
                  data-testid="tournament-announcement-remove"
                  @click="removeAnnouncement(idx)"
                >
                  ×
                </button>
              </div>
              <button
                v-if="tForm.announcements.length < ANNOUNCEMENT_MAX_LINES"
                type="button"
                class="text-sm font-medium text-brand-600 dark:text-brand-400 hover:underline"
                data-testid="tournament-announcement-add"
                @click="tForm.announcements.push('')"
              >
                + Add announcement
              </button>
              <p
                id="tournament-announcement-help"
                class="mt-1 text-xs text-fg-muted"
              >
                Shown on the tournament card and banner, one per page load,
                chosen at random. Remove them all for none.
              </p>
            </div>

            <!-- Logo -->
            <div class="mb-4">
              <label class="block text-sm font-medium text-fg mb-1">Logo</label>
              <div class="flex items-center gap-4">
                <!-- Preview -->
                <img
                  v-if="tLogoPreview || editingTournament?.logo_url"
                  :src="tLogoPreview || editingTournament.logo_url"
                  alt="Tournament logo preview"
                  class="w-16 h-16 rounded-md object-contain border border-line bg-white p-1"
                  data-testid="tournament-logo-preview"
                />
                <div
                  v-else
                  class="w-16 h-16 rounded-md bg-surface-alt flex items-center justify-center"
                >
                  <svg
                    class="w-8 h-8 text-fg-muted"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"
                    />
                  </svg>
                </div>
                <!-- Upload button -->
                <div class="flex-1">
                  <input
                    type="file"
                    ref="tLogoInput"
                    @change="handleTournamentLogoSelect"
                    accept="image/png,image/jpeg,image/jpg"
                    class="hidden"
                  />
                  <button
                    type="button"
                    @click="$refs.tLogoInput.click()"
                    :disabled="tUploadingLogo"
                    class="px-3 py-2 text-sm font-medium text-fg bg-card border border-line rounded-md hover:bg-surface-alt disabled:opacity-50"
                  >
                    {{ tUploadingLogo ? 'Uploading...' : 'Choose Image' }}
                  </button>
                  <p class="mt-1 text-xs text-fg-muted">
                    PNG, square, transparent background, max 2MB. Upload just
                    the shield, not the wordmark: the logo shows small, next to
                    the tournament name, on light and dark pages.
                  </p>
                </div>
              </div>
            </div>

            <!-- Active -->
            <div class="mb-6 flex items-center gap-2">
              <input
                v-model="tForm.is_active"
                id="is_active"
                type="checkbox"
                class="h-4 w-4 text-brand-600 border-line rounded-sm"
              />
              <label for="is_active" class="text-sm text-fg"
                >Visible to fans (active)</label
              >
            </div>

            <div class="flex justify-end gap-3">
              <button
                type="button"
                @click="closeTournamentModal"
                class="px-4 py-2 text-sm font-medium text-fg bg-surface-alt hover:bg-line rounded-md"
              >
                Cancel
              </button>
              <button
                type="submit"
                :disabled="tFormLoading"
                class="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-md disabled:opacity-50"
              >
                {{
                  tFormLoading
                    ? 'Saving...'
                    : editingTournament
                      ? 'Update'
                      : 'Create'
                }}
              </button>
            </div>
          </form>
          <InstagramTagsEditor
            v-if="editingTournament?.id"
            kind="tournaments"
            :entity-id="editingTournament.id"
          />
        </div>
      </div>
    </div>

    <!-- ===== Add / Edit Match Modal ===== -->
    <div v-if="showMatchModal" class="modal-overlay" @click="closeMatchModal">
      <div class="modal-content modal-content-wide" @click.stop>
        <div class="p-6">
          <h3 class="text-lg font-medium text-fg mb-4">
            {{ editingMatch ? 'Edit Match' : 'Add Match' }}
          </h3>
          <form @submit.prevent="saveMatch">
            <!-- Our team + opponent -->
            <!-- Edit mode: show teams as read-only text with swap option -->
            <div
              v-if="editingMatch"
              class="mb-4 p-3 bg-surface-alt rounded-md border border-line flex items-center gap-2"
            >
              <span class="text-sm font-medium text-fg flex-1 text-right">{{
                editingMatch.home_team?.name
              }}</span>
              <span class="text-xs text-fg-muted font-mono">vs</span>
              <span class="text-sm font-medium text-fg flex-1">{{
                editingMatch.away_team?.name
              }}</span>
              <button
                type="button"
                @click="swapHomeAway"
                class="ml-2 text-xs text-brand-600 dark:text-brand-300 hover:text-brand-800 dark:hover:text-brand-200 border border-brand-300 rounded-sm px-2 py-0.5"
                title="Swap home and away teams"
              >
                ⇄ Swap
              </button>
            </div>
            <!-- Add mode: both sides named directly. A tournament often has
                 no "our team" — an admin loading a bracket may track neither
                 side (SB-819). -->
            <div v-else class="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Home Team *</label
                >
                <TeamCombobox
                  v-model="mForm.home_team_id"
                  v-model:create-name="mForm.home_team_name"
                  :teams="teamOptions"
                  :age-group-id="mForm.age_group_id"
                  include-other-age-groups
                  allow-create
                  required
                  placeholder="Search teams…"
                />
              </div>
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Away Team *</label
                >
                <TeamCombobox
                  v-model="mForm.away_team_id"
                  v-model:create-name="mForm.away_team_name"
                  :teams="teamOptions"
                  :age-group-id="mForm.age_group_id"
                  include-other-age-groups
                  allow-create
                  required
                  placeholder="Search teams…"
                />
              </div>
            </div>

            <!-- Date + kickoff time -->
            <div class="grid grid-cols-2 gap-4 mb-4">
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Match Date *</label
                >
                <input
                  v-model="mForm.match_date"
                  type="date"
                  required
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                />
              </div>
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Kick-off Time</label
                >
                <input
                  v-model="mForm.scheduled_kickoff"
                  type="time"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                />
              </div>
            </div>

            <!-- Round + Group -->
            <div class="grid grid-cols-2 gap-4 mb-4">
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Round</label
                >
                <select
                  v-model="mForm.tournament_round"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                >
                  <option value="">— none —</option>
                  <option
                    v-for="(label, key) in ROUND_LABELS"
                    :key="key"
                    :value="key"
                  >
                    {{ label }}
                  </option>
                </select>
              </div>
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Group</label
                >
                <input
                  v-model="mForm.tournament_group"
                  type="text"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  placeholder="e.g. Group A"
                />
              </div>
            </div>

            <!-- Age group + Season (hidden defaults when creating) -->
            <div v-if="!editingMatch" class="grid grid-cols-2 gap-4 mb-4">
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Age Group *</label
                >
                <select
                  v-model="mForm.age_group_id"
                  required
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                >
                  <option :value="null" disabled>— select —</option>
                  <option v-for="ag in ageGroups" :key="ag.id" :value="ag.id">
                    {{ ag.name }}
                  </option>
                </select>
              </div>
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Season *</label
                >
                <select
                  v-model="mForm.season_id"
                  required
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                >
                  <option :value="null" disabled>— select —</option>
                  <option v-for="s in seasons" :key="s.id" :value="s.id">
                    {{ s.name }}
                  </option>
                </select>
              </div>
            </div>

            <!-- Score + Status -->
            <div class="grid grid-cols-3 gap-4 mb-4">
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Home Score</label
                >
                <input
                  v-model.number="mForm.home_score"
                  type="number"
                  min="0"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  placeholder="—"
                />
              </div>
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Away Score</label
                >
                <input
                  v-model.number="mForm.away_score"
                  type="number"
                  min="0"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                  placeholder="—"
                />
              </div>
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Status</label
                >
                <select
                  v-model="mForm.match_status"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-brand-500"
                >
                  <option value="scheduled">Scheduled</option>
                  <option value="completed">Completed</option>
                  <option value="cancelled">Cancelled</option>
                </select>
              </div>
            </div>

            <!-- Penalty Shootout Scores (only shown when regulation ends in a draw) -->
            <div
              v-if="
                mForm.home_score != null &&
                mForm.away_score != null &&
                mForm.home_score === mForm.away_score
              "
              class="grid grid-cols-2 gap-4 mb-6 p-3 bg-yellow-50 border border-yellow-200 rounded-md"
            >
              <div class="col-span-2 text-xs font-medium text-yellow-800 mb-1">
                Draw after regulation — enter penalty shootout scores (optional)
              </div>
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Home Pens</label
                >
                <input
                  v-model.number="mForm.home_penalty_score"
                  type="number"
                  min="0"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-yellow-500"
                  placeholder="—"
                />
              </div>
              <div>
                <label class="block text-sm font-medium text-fg mb-1"
                  >Away Pens</label
                >
                <input
                  v-model.number="mForm.away_penalty_score"
                  type="number"
                  min="0"
                  class="w-full px-3 py-2 bg-card text-fg border border-line rounded-md focus:outline-hidden focus:ring-2 focus:ring-yellow-500"
                  placeholder="—"
                />
              </div>
            </div>
            <div v-else class="mb-6"></div>

            <div class="flex justify-end gap-3">
              <button
                type="button"
                @click="closeMatchModal"
                class="px-4 py-2 text-sm font-medium text-fg bg-surface-alt hover:bg-line rounded-md"
              >
                Cancel
              </button>
              <button
                type="submit"
                :disabled="mFormLoading"
                class="px-4 py-2 text-sm font-medium text-white bg-brand-600 hover:bg-brand-700 rounded-md disabled:opacity-50"
              >
                {{
                  mFormLoading
                    ? 'Saving...'
                    : editingMatch
                      ? 'Update'
                      : 'Add Match'
                }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../../config/api';
import { errorMessage } from '../../utils/apiError';
import { bustApiCache } from '../../utils/swCache';
import { ROUND_LABELS_LONG as ROUND_LABELS } from '../../utils/tournamentRounds';
import TeamCombobox from '../ui/TeamCombobox.vue';
import InstagramTagsEditor from './InstagramTagsEditor.vue';

// Mirror the tournaments_announcement_check and TournamentCreate (SB-1797,
// SB-1973): up to 5 lines, each one line on a phone.
const ANNOUNCEMENT_MAX = 160;
const ANNOUNCEMENT_MAX_LINES = 5;

// The stored text (one message per line) <-> the form's list. An empty list
// still shows one empty input to type into.
const announcementList = text => {
  const lines = (text || '')
    .split('\n')
    .map(l => l.trim())
    .filter(Boolean);
  return lines.length ? lines : [''];
};
const announcementPayload = list =>
  (list || [])
    .map(l => (l || '').trim())
    .filter(Boolean)
    .join('\n');

export default {
  name: 'AdminTournaments',
  components: { TeamCombobox, InstagramTagsEditor },
  setup() {
    const authStore = useAuthStore();

    // ── reference data ──
    const ageGroups = ref([]);
    const seasons = ref([]);
    const allTeams = ref([]);

    // Both sides of a fixture pick from every team, including the lightweight
    // tournament-only ones that have no league at all (SB-817, SB-819).
    const teamOptions = computed(() =>
      [...allTeams.value].sort((a, b) =>
        (a.name || '').localeCompare(b.name || '')
      )
    );

    // ── tournament list ──
    const tournaments = ref([]);
    const loading = ref(true);
    const error = ref(null);

    // ── expanded tournament + its matches ──
    const selectedTournamentId = ref(null);
    const selectedMatches = ref([]);
    // Exact number of matches in the expanded tournament. Larger than
    // selectedMatches.length when the list was cut short.
    const selectedMatchTotal = ref(0);
    const matchesLoading = ref(false);
    // cache counts so the collapsed rows stay accurate
    const matchCountCache = ref({});

    // ── tournament modal ──
    const showTournamentModal = ref(false);
    const editingTournament = ref(null);
    const tFormLoading = ref(false);
    const tForm = ref(emptyTournamentForm());
    const tLogoPreview = ref(null);
    const tSelectedLogoFile = ref(null);
    const tUploadingLogo = ref(false);

    // ── match modal ──
    const showMatchModal = ref(false);
    const editingMatch = ref(null);
    const activeTournamentId = ref(null);
    const mFormLoading = ref(false);
    const mForm = ref(emptyMatchForm());

    // ─────────────────────────────────────────────
    // Helpers
    // ─────────────────────────────────────────────

    function emptyTournamentForm() {
      return {
        name: '',
        season_id: null,
        start_date: '',
        end_date: '',
        location: '',
        description: '',
        announcements: [''],
        age_group_ids: [],
        is_active: true,
      };
    }

    // Newest season by start date — the default for a new tournament (matches
    // the Tournaments view, which defaults to the current/newest season).
    const newestSeasonId = () => {
      if (!seasons.value.length) return null;
      return [...seasons.value].sort(
        (a, b) => new Date(b.start_date) - new Date(a.start_date)
      )[0].id;
    };

    function emptyMatchForm() {
      return {
        home_team_id: null,
        home_team_name: '',
        away_team_id: null,
        away_team_name: '',
        match_date: '',
        scheduled_kickoff: '',
        tournament_round: '',
        tournament_group: '',
        age_group_id: null,
        season_id: null,
        home_score: null,
        away_score: null,
        home_penalty_score: null,
        away_penalty_score: null,
        match_status: 'scheduled',
      };
    }

    const formatDate = d =>
      d ? new Date(d + 'T00:00:00').toLocaleDateString() : '';

    const formatRound = r => ROUND_LABELS[r] || r || '—';

    const statusClass = status => {
      const map = {
        scheduled: 'text-fg-muted',
        completed: 'text-green-700 font-medium',
        cancelled: 'text-red-500',
        live: 'text-brand-600 font-medium',
        in_progress: 'text-brand-600 font-medium',
      };
      return map[status] || 'text-fg-muted';
    };

    const matchCountFor = id => matchCountCache.value[id] ?? 0;

    // ─────────────────────────────────────────────
    // Data fetching
    // ─────────────────────────────────────────────

    const fetchReferenceData = async () => {
      const [teamsData, ageGroupsData, seasonsData] = await Promise.all([
        authStore.apiRequest(
          `${getApiBaseUrl()}/api/teams?for_match_edit=true`,
          { method: 'GET' }
        ),
        authStore.apiRequest(`${getApiBaseUrl()}/api/age-groups`, {
          method: 'GET',
        }),
        authStore.apiRequest(`${getApiBaseUrl()}/api/seasons`, {
          method: 'GET',
        }),
      ]);
      allTeams.value = teamsData || [];
      ageGroups.value = ageGroupsData || [];
      seasons.value = seasonsData || [];

      // Pre-select current season in match form default
      const currentSeason = seasons.value.find(s => {
        const now = new Date();
        return new Date(s.start_date) <= now && new Date(s.end_date) >= now;
      });
      if (currentSeason) mForm.value.season_id = currentSeason.id;
    };

    const fetchTournaments = async () => {
      try {
        loading.value = true;
        error.value = null;
        const data = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/admin/tournaments`,
          { method: 'GET' }
        );
        tournaments.value = data || [];
        // seed count cache from full detail if we have it, else zero
        tournaments.value.forEach(t => {
          if (matchCountCache.value[t.id] == null)
            matchCountCache.value[t.id] = 0;
        });
      } catch (err) {
        error.value = err.message;
      } finally {
        loading.value = false;
      }
    };

    const fetchTournamentMatches = async tournamentId => {
      matchesLoading.value = true;
      try {
        // The detail call returns at most one response's worth of rows, so
        // its length under-reports a big tournament. The exact total is asked
        // for separately; if that fails the loaded rows are all we know.
        const [data, counted] = await Promise.all([
          authStore.apiRequest(
            `${getApiBaseUrl()}/api/tournaments/${tournamentId}`,
            { method: 'GET' }
          ),
          authStore
            .apiRequest(
              `${getApiBaseUrl()}/api/tournaments/${tournamentId}/matches?limit=1`,
              { method: 'GET' }
            )
            .catch(() => null),
        ]);
        selectedMatches.value = data?.matches || [];
        const loaded = selectedMatches.value.length;
        const total =
          typeof counted?.total === 'number'
            ? Math.max(counted.total, loaded)
            : loaded;
        selectedMatchTotal.value = total;
        matchCountCache.value[tournamentId] = total;
        // Keep tournament.match_count in sync for the accordion header
        const t = tournaments.value.find(x => x.id === tournamentId);
        if (t) t.match_count = total;
      } catch (err) {
        error.value = err.message;
      } finally {
        matchesLoading.value = false;
      }
    };

    // ─────────────────────────────────────────────
    // Tournament accordion
    // ─────────────────────────────────────────────

    const toggleTournament = async tournament => {
      if (selectedTournamentId.value === tournament.id) {
        selectedTournamentId.value = null;
        selectedMatches.value = [];
        selectedMatchTotal.value = 0;
      } else {
        selectedTournamentId.value = tournament.id;
        await fetchTournamentMatches(tournament.id);
      }
    };

    // ─────────────────────────────────────────────
    // Tournament CRUD
    // ─────────────────────────────────────────────

    const openCreateTournament = () => {
      editingTournament.value = null;
      tForm.value = emptyTournamentForm();
      tForm.value.season_id = newestSeasonId();
      tLogoPreview.value = null;
      tSelectedLogoFile.value = null;
      showTournamentModal.value = true;
    };

    const openEditTournament = tournament => {
      editingTournament.value = tournament;
      tForm.value = {
        name: tournament.name,
        season_id: tournament.season_id ?? null,
        start_date: tournament.start_date,
        end_date: tournament.end_date || '',
        location: tournament.location || '',
        description: tournament.description || '',
        announcements: announcementList(tournament.announcement),
        age_group_ids: (tournament.age_groups || []).map(ag => ag.id),
        is_active: tournament.is_active,
      };
      tLogoPreview.value = null;
      tSelectedLogoFile.value = null;
      showTournamentModal.value = true;
    };

    const handleTournamentLogoSelect = event => {
      const file = event.target.files[0];
      if (!file) return;

      const allowedTypes = ['image/png', 'image/jpeg', 'image/jpg'];
      if (!allowedTypes.includes(file.type)) {
        error.value = 'Invalid file type. Please select a PNG or JPG image.';
        return;
      }

      const maxSize = 2 * 1024 * 1024;
      if (file.size > maxSize) {
        error.value = `File too large. Maximum size is 2MB. Your file: ${(file.size / 1024 / 1024).toFixed(2)}MB`;
        return;
      }

      tSelectedLogoFile.value = file;

      const reader = new FileReader();
      reader.onload = e => {
        tLogoPreview.value = e.target.result;
      };
      reader.readAsDataURL(file);
      error.value = null;
    };

    const uploadTournamentLogo = async tournamentId => {
      if (!tSelectedLogoFile.value || !tournamentId) return;

      tUploadingLogo.value = true;
      try {
        const formData = new FormData();
        formData.append('file', tSelectedLogoFile.value);

        // Use fetch directly for file upload - don't set Content-Type
        // (browser sets it automatically with multipart boundary)
        const token = localStorage.getItem('auth_token');
        const fetchResponse = await fetch(
          `${getApiBaseUrl()}/api/admin/tournaments/${tournamentId}/logo`,
          {
            method: 'POST',
            headers: {
              Authorization: `Bearer ${token}`,
            },
            body: formData,
          }
        );

        if (!fetchResponse.ok) {
          const errorData = await fetchResponse.json();
          throw new Error(errorMessage(errorData, 'Failed to upload logo'));
        }

        // Raw fetch, so the auth store's post-write cache bust doesn't run
        // for us — do it here or the tournament keeps the old logo (SB-902).
        await bustApiCache();

        tLogoPreview.value = null;
        tSelectedLogoFile.value = null;
      } finally {
        tUploadingLogo.value = false;
      }
    };

    const removeAnnouncement = idx => {
      tForm.value.announcements.splice(idx, 1);
      if (tForm.value.announcements.length === 0) {
        tForm.value.announcements.push('');
      }
    };

    const saveTournament = async () => {
      tFormLoading.value = true;
      try {
        const payload = { ...tForm.value };
        if (!payload.end_date) payload.end_date = null;
        if (!payload.location) payload.location = null;
        if (!payload.description) payload.description = null;
        // Always sent: an empty string clears it server-side (SB-1797).
        payload.announcement = announcementPayload(payload.announcements);
        delete payload.announcements;

        let tournamentId;
        if (editingTournament.value) {
          tournamentId = editingTournament.value.id;
          await authStore.apiRequest(
            `${getApiBaseUrl()}/api/admin/tournaments/${tournamentId}`,
            { method: 'PUT', body: JSON.stringify(payload) }
          );
        } else {
          const created = await authStore.apiRequest(
            `${getApiBaseUrl()}/api/admin/tournaments`,
            { method: 'POST', body: JSON.stringify(payload) }
          );
          tournamentId = created?.id;
        }

        // Upload logo after save so create mode has an id to attach to
        if (tSelectedLogoFile.value && tournamentId) {
          await uploadTournamentLogo(tournamentId);
        }

        await fetchTournaments();
        closeTournamentModal();
      } catch (err) {
        error.value = err.message;
      } finally {
        tFormLoading.value = false;
      }
    };

    const deleteTournament = async tournament => {
      if (
        !confirm(
          `Delete "${tournament.name}"? Matches linked to it will be unlinked but not deleted.`
        )
      )
        return;
      try {
        await authStore.apiRequest(
          `${getApiBaseUrl()}/api/admin/tournaments/${tournament.id}`,
          { method: 'DELETE' }
        );
        if (selectedTournamentId.value === tournament.id) {
          selectedTournamentId.value = null;
          selectedMatches.value = [];
          selectedMatchTotal.value = 0;
        }
        await fetchTournaments();
      } catch (err) {
        error.value = err.message;
      }
    };

    const closeTournamentModal = () => {
      showTournamentModal.value = false;
      editingTournament.value = null;
      tForm.value = emptyTournamentForm();
      tLogoPreview.value = null;
      tSelectedLogoFile.value = null;
    };

    // ─────────────────────────────────────────────
    // Match CRUD
    // ─────────────────────────────────────────────

    const openAddMatch = tournament => {
      editingMatch.value = null;
      activeTournamentId.value = tournament.id;
      // pre-fill age group from tournament if set
      const base = emptyMatchForm();
      if (tournament.age_group_id) base.age_group_id = tournament.age_group_id;
      mForm.value = base;
      showMatchModal.value = true;
    };

    const openEditMatch = match => {
      editingMatch.value = match;
      mForm.value = {
        home_team_id: null,
        home_team_name: '',
        away_team_id: null,
        away_team_name: '',
        match_date: match.match_date,
        scheduled_kickoff: match.scheduled_kickoff
          ? (() => {
              const d = new Date(match.scheduled_kickoff);
              return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
            })()
          : '',
        tournament_round: match.tournament_round || '',
        tournament_group: match.tournament_group || '',
        age_group_id: null,
        season_id: null,
        home_score: match.home_score ?? null,
        away_score: match.away_score ?? null,
        home_penalty_score: match.home_penalty_score ?? null,
        away_penalty_score: match.away_penalty_score ?? null,
        match_status: match.match_status,
      };
      showMatchModal.value = true;
    };

    const swapHomeAway = () => {
      if (!editingMatch.value) return;
      const m = editingMatch.value;
      // Swap the team objects in the local match record (display only)
      const tmp = m.home_team;
      m.home_team = m.away_team;
      m.away_team = tmp;
      // Also swap scores if set
      const tmpScore = mForm.value.home_score;
      mForm.value.home_score = mForm.value.away_score;
      mForm.value.away_score = tmpScore;
      // Flag for the save payload
      mForm.value._swap_teams = !mForm.value._swap_teams;
    };

    const saveMatch = async () => {
      mFormLoading.value = true;
      try {
        const kickoffDatetime = t =>
          t && mForm.value.match_date
            ? new Date(`${mForm.value.match_date}T${t}:00`).toISOString()
            : t || null;
        if (editingMatch.value) {
          // Update: score/status/round/group/date fields; optionally swap teams
          const isDrawn =
            mForm.value.home_score != null &&
            mForm.value.away_score != null &&
            mForm.value.home_score === mForm.value.away_score;
          const payload = {
            match_date: mForm.value.match_date,
            home_score: mForm.value.home_score,
            away_score: mForm.value.away_score,
            home_penalty_score: isDrawn ? mForm.value.home_penalty_score : null,
            away_penalty_score: isDrawn ? mForm.value.away_penalty_score : null,
            match_status: mForm.value.match_status,
            tournament_round: mForm.value.tournament_round || null,
            tournament_group: mForm.value.tournament_group || null,
            scheduled_kickoff: kickoffDatetime(mForm.value.scheduled_kickoff),
            ...(mForm.value._swap_teams ? { swap_home_away: true } : {}),
          };
          await authStore.apiRequest(
            `${getApiBaseUrl()}/api/admin/tournaments/${selectedTournamentId.value}/matches/${editingMatch.value.id}`,
            { method: 'PUT', body: JSON.stringify(payload) }
          );
        } else {
          const isDrawn =
            mForm.value.home_score != null &&
            mForm.value.away_score != null &&
            mForm.value.home_score === mForm.value.away_score;
          const payload = {
            // Per side exactly one field: a picked team wins, a deliberate
            // "create new team" falls back to the name (SB-817).
            ...(mForm.value.home_team_id != null
              ? { home_team_id: mForm.value.home_team_id }
              : { home_team_name: mForm.value.home_team_name }),
            ...(mForm.value.away_team_id != null
              ? { away_team_id: mForm.value.away_team_id }
              : { away_team_name: mForm.value.away_team_name }),
            match_date: mForm.value.match_date,
            age_group_id: mForm.value.age_group_id,
            season_id: mForm.value.season_id,
            tournament_round: mForm.value.tournament_round || null,
            tournament_group: mForm.value.tournament_group || null,
            scheduled_kickoff: kickoffDatetime(mForm.value.scheduled_kickoff),
            home_score: mForm.value.home_score,
            away_score: mForm.value.away_score,
            home_penalty_score: isDrawn ? mForm.value.home_penalty_score : null,
            away_penalty_score: isDrawn ? mForm.value.away_penalty_score : null,
            match_status: mForm.value.match_status,
          };
          await authStore.apiRequest(
            `${getApiBaseUrl()}/api/admin/tournaments/${activeTournamentId.value}/matches`,
            { method: 'POST', body: JSON.stringify(payload) }
          );
        }
        await fetchTournamentMatches(selectedTournamentId.value);
        closeMatchModal();
      } catch (err) {
        error.value = err.message;
      } finally {
        mFormLoading.value = false;
      }
    };

    const deleteMatch = async match => {
      if (!confirm('Delete this match?')) return;
      try {
        await authStore.apiRequest(
          `${getApiBaseUrl()}/api/admin/tournaments/${selectedTournamentId.value}/matches/${match.id}`,
          { method: 'DELETE' }
        );
        await fetchTournamentMatches(selectedTournamentId.value);
      } catch (err) {
        error.value = err.message;
      }
    };

    const closeMatchModal = () => {
      showMatchModal.value = false;
      editingMatch.value = null;
      mForm.value = emptyMatchForm();
    };

    // ─────────────────────────────────────────────
    // Init
    // ─────────────────────────────────────────────

    onMounted(async () => {
      await Promise.all([fetchTournaments(), fetchReferenceData()]);
    });

    return {
      ANNOUNCEMENT_MAX,
      ANNOUNCEMENT_MAX_LINES,
      removeAnnouncement,
      // data
      tournaments,
      loading,
      error,
      ageGroups,
      seasons,
      teamOptions,
      selectedTournamentId,
      selectedMatches,
      selectedMatchTotal,
      matchesLoading,
      // tournament modal
      showTournamentModal,
      editingTournament,
      tFormLoading,
      tForm,
      tLogoPreview,
      tUploadingLogo,
      handleTournamentLogoSelect,
      // match modal
      showMatchModal,
      editingMatch,
      mFormLoading,
      mForm,
      // helpers
      formatDate,
      formatRound,
      ROUND_LABELS,
      statusClass,
      matchCountFor,
      // tournament actions
      toggleTournament,
      openCreateTournament,
      openEditTournament,
      saveTournament,
      deleteTournament,
      closeTournamentModal,
      // match actions
      openAddMatch,
      openEditMatch,
      swapHomeAway,
      saveMatch,
      deleteMatch,
      closeMatchModal,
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
  max-width: 520px;
  width: 90%;
  max-height: 90vh;
  overflow-y: auto;
}
.modal-content-wide {
  max-width: 680px;
}
</style>
