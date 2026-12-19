<template>
  <div class="min-h-screen bg-surface">
    <!-- A match's details at /matches/:id (SB-2171), over the tab it was
         opened from. Every way in — a row in Fixtures or Tournaments, a push
         notification, an old ?matchId= link — is this one page, so Back
         closes it and the address can be shared. ModalOverlay gives it the
         close affordances, scroll lock and dialog semantics (SB-896). -->
    <ModalOverlay
      v-if="openMatchId"
      label="Match details"
      max-width="max-w-6xl"
      close-label="Close match details"
      @close="closeMatch"
    >
      <MatchDetailView
        :key="openMatchId"
        :matchId="openMatchId"
        :auto-open-share="matchState.mtShare === true"
        :is-motw="!!matchState.mtMotw"
        :motw-blurb="matchState.mtMotw?.blurb ?? null"
        :motw-reasons="matchState.mtMotw?.reasons ?? null"
        :motw-week-number="matchState.mtMotw?.pick_number ?? null"
        v-bind="
          matchState.mtBackLabel ? { backLabel: matchState.mtBackLabel } : {}
        "
        @back="closeMatch"
      />
    </ModalOverlay>

    <!-- PWA chrome: install prompt, offline indicator, update banner -->
    <InstallBanner />
    <NotificationSetupGuide />
    <OfflineIndicator />
    <UpdateAvailablePrompt />

    <!-- Navigation -->
    <AuthNav @show-login="showLoginModal = true" @logout="handleLogout" />

    <!-- Login Modal -->
    <div v-if="showLoginModal" class="modal-overlay" @click="closeModal">
      <div class="modal-content" @click.stop>
        <button @click="closeModal" class="modal-close">×</button>
        <ResetPasswordForm
          v-if="resetToken"
          :token="resetToken"
          @back-to-login="
            () => {
              resetToken = null;
              showForgotPassword = false;
            }
          "
        />
        <ForgotPasswordForm
          v-else-if="showForgotPassword"
          @back-to-login="showForgotPassword = false"
        />
        <LoginForm
          v-else
          @login-success="handleLoginSuccess"
          @show-forgot-password="showForgotPassword = true"
        />
      </div>
    </div>

    <!-- Main Content -->
    <div class="container mx-auto px-4 pt-2 pb-8">
      <!-- Public privacy policy (SB-1310): /privacy renders for everyone,
           signed in or not, without waiting on auth. -->
      <PrivacyPolicy v-if="isPrivacyPage" />

      <!-- OAuth consent (SB-1970): a connector such as Claude asks to act for
           the signed-in user. Signed out, the login modal opens first. -->
      <OAuthConsent
        v-if="
          isOAuthConsentPage &&
          !authStore.state.loading &&
          authStore.state.session
        "
      />

      <!-- Loading indicator -->
      <div
        v-if="authStore.state.loading && !isPrivacyPage"
        class="loading-container"
      >
        <div class="loading-spinner"></div>
        <p>Loading...</p>
      </div>

      <!-- Auth Error Display -->
      <div v-if="authStore.state.error" class="error-banner">
        <p>{{ authStore.state.error }}</p>
        <button @click="authStore.clearError()" class="error-close">×</button>
      </div>

      <!-- Content based on auth status -->
      <div
        v-if="
          !authStore.state.loading &&
          !isPrivacyPage &&
          !(isOAuthConsentPage && authStore.state.session)
        "
      >
        <!-- Unauthenticated view -->
        <div v-if="!authStore.state.session" class="max-w-4xl mx-auto">
          <!-- Hero (inside loading guard — renders exactly once) -->
          <div
            class="text-center mb-8 rounded-2xl py-14 px-6 text-white shadow-lg relative overflow-hidden"
            style="
              background-image: url('/hero-goal.png');
              background-size: cover;
              background-position: center;
            "
          >
            <div class="absolute inset-0 bg-brand-700/55 rounded-2xl"></div>
            <div class="relative z-10">
              <h1 class="text-3xl sm:text-4xl font-bold mb-3 tracking-tight">
                The table you've been missing.
              </h1>
              <p class="text-lg text-slate-300 max-w-xl mx-auto">
                Community-built standings for the top youth soccer leagues in
                the US. Invite-only.
              </p>
              <div class="mt-7 flex flex-col sm:flex-row gap-3 justify-center">
                <button
                  @click="showInviteRequestModal = true"
                  class="bg-white text-brand-700 px-8 py-3 rounded-lg font-semibold hover:bg-slate-100 transition-colors text-base shadow-sm"
                >
                  Request Invite
                </button>
                <button
                  @click="showLoginModal = true"
                  class="bg-white/10 text-white px-8 py-3 rounded-lg font-semibold hover:bg-white/20 transition-colors text-base border border-white/40"
                >
                  Login
                </button>
              </div>
            </div>
          </div>
          <!-- Product Preview -->
          <LandingPreview />
        </div>

        <!-- Invite Request Modal -->
        <div
          v-if="showInviteRequestModal"
          class="modal-overlay"
          @click="showInviteRequestModal = false"
        >
          <div class="modal-content p-6" @click.stop>
            <button @click="showInviteRequestModal = false" class="modal-close">
              ×
            </button>
            <h3 class="text-xl font-bold text-fg mb-2">Request Invite</h3>
            <p class="text-fg-muted mb-5">
              Missing Table is currently invite-only. Please provide your
              information and we'll reach out when spots are available.
            </p>
            <InviteRequestForm @cancel="showInviteRequestModal = false" />
          </div>
        </div>

        <!--
          Tabs + Content card (authenticated users).

          `overflow-clip`, not `overflow-hidden` (SB-1101). Both clip the tab
          strip to the card's rounded corners, but `hidden` also makes this card
          a scroll container, and `position: sticky` inside a scroll container
          that never scrolls never moves. The day and league headers in the
          matches list are sticky, so this has to be `clip`, which clips without
          creating that container.
        -->
        <div
          v-if="authStore.state.session"
          class="bg-card rounded-xl shadow-sm ring-1 ring-line overflow-clip"
        >
          <nav
            class="flex space-x-1 border-b border-line overflow-x-auto px-2"
            aria-label="Tabs"
          >
            <button
              v-for="tab in availableTabs"
              :key="tab.id"
              :data-testid="`tab-${tab.id}`"
              :aria-current="currentTab === tab.id ? 'page' : undefined"
              @click="
                tab.id === 'live' ? handleLiveTabClick() : (currentTab = tab.id)
              "
              :class="[
                currentTab === tab.id
                  ? 'border-b-2 border-brand-500 text-brand-500 dark:border-brand-300 dark:text-brand-300'
                  : tab.isLive
                    ? 'text-red-600 hover:text-red-700 live-tab-pulse border-b-2 border-transparent'
                    : 'text-fg-muted hover:text-fg border-b-2 border-transparent hover:border-line',
                'px-4 py-3 font-medium text-sm whitespace-nowrap transition-colors',
              ]"
            >
              <span v-if="tab.isLive" class="live-dot"></span>
              <!-- Before the label, not after: on a phone the tab strip
                   scrolls and Tournaments sits half off screen, which hid a
                   trailing dot (SB-1797). -->
              <span
                v-if="
                  tab.id === 'match-center' &&
                  currentTab !== 'match-center' &&
                  tournamentAnnouncements.hasUnseen.value
                "
                class="announcement-dot"
                data-testid="tournaments-announcement-dot"
                ><span class="sr-only">New announcement</span></span
              >
              {{ tab.name }}
              <span
                v-if="tab.isBeta"
                class="beta-badge"
                data-testid="beta-badge"
                aria-label="Beta feature"
                >Beta</span
              >
              <span
                v-if="
                  tab.id === 'admin' &&
                  authStore.isAdmin.value &&
                  adminAttention.total.value > 0
                "
                class="admin-attention-dot"
                data-testid="admin-attention-dot"
                :title="adminAttention.tooltip.value"
                :aria-label="`Needs attention: ${adminAttention.tooltip.value}`"
              ></span>
            </button>
          </nav>
          <!-- Standings -->
          <div v-if="currentTab === 'table'" class="p-4">
            <LeagueTable
              :key="linkKeys.table"
              :initial-age-group-id="tableLink.ageGroupId"
              :initial-league-id="tableLink.leagueId"
              :initial-division-id="tableLink.divisionId"
              :initial-season-id="tableLink.seasonId"
              :initial-match-type="tableLink.matchType"
              :filter-key="namesTable(tableLink) ? linkKeys.table + 1 : 0"
              @navigate-to-team="handleNavigateToTeam"
              @filters-changed="onTableFilters"
            />
          </div>

          <!-- Matches -->
          <div v-if="currentTab === 'scores'" class="p-4">
            <MatchesView
              :key="linkKeys.scores"
              :initial-age-group-id="fixturesLink.ageGroupId"
              :initial-league-id="fixturesLink.leagueId"
              :initial-club-id="fixturesLink.clubId"
              :initial-team-id="fixturesLink.teamId"
              :initial-season-id="fixturesLink.seasonId"
              :initial-match-type-id="fixturesLink.matchTypeId"
              :initial-division-ids="fixturesLink.divisionIds"
              :initial-view-tab="fixturesLink.viewTab"
              :filter-key="
                namesFixtures(fixturesLink) ? linkKeys.scores + 1 : 0
              "
              @filters-changed="onFixturesFilters"
            />
          </div>

          <!-- Match Center -->
          <div v-if="currentTab === 'match-center'" class="p-4">
            <TournamentMatchCenter />
          </div>

          <!-- Rating: Power Rating + cross-conference leaderboards (SB-1785, SB-2152) -->
          <div v-if="currentTab === 'ranking'" class="p-4">
            <RankingView
              :key="linkKeys.ranking"
              :initial-age-group="rankingLink.ageGroup"
              :initial-league="rankingLink.league"
              :initial-team="rankingLink.team"
              :initial-view="rankingLink.view"
              @navigate-to-team="handleNavigateToTeam"
              @view-changed="onRankingView"
              @filters-changed="onRankingFilters"
            />
          </div>

          <!-- QoP Rankings -->
          <div v-if="currentTab === 'qop'" class="p-4">
            <QoPStandings />
          </div>

          <!-- Add Fixture form (auth required; tab id add-match) -->
          <div v-if="currentTab === 'add-match'" class="p-4">
            <div v-if="!authStore.isAuthenticated" class="auth-required">
              <p>You must be logged in to add fixtures.</p>
              <button @click="showLoginModal = true" class="login-prompt-btn">
                Login
              </button>
            </div>
            <div v-else-if="!authStore.canManageTeam" class="permission-denied">
              <p>You need team manager or admin permissions to add fixtures.</p>
            </div>
            <MatchForm v-else />
          </div>

          <!-- Profile (auth required) -->
          <div v-if="currentTab === 'profile'" class="p-2 sm:p-4">
            <ProfileRouter
              @logout="handleLogout"
              @switch-tab="handleSwitchTab"
            />
          </div>

          <!-- My Club (players only) -->
          <div v-if="currentTab === 'my-club'" class="p-4">
            <TeamRosterRouter
              :player-id="playerId"
              :view="myClubLink.view"
              :team-id="myClubLink.teamId"
              :age-group-id="myClubLink.ageGroupId"
              @navigate="onMyClubNavigate"
              @open-match="
                id => openMatch(router, id, { backLabel: 'My Club' })
              "
              @player-changed="onPlayerChanged"
            />
          </div>

          <!-- MT AI chat (SB-1500): only listed when /api/ai/status is enabled -->
          <div v-if="currentTab === 'chat'" class="p-4">
            <AiChat />
          </div>

          <!-- Admin Panel (admin only) -->
          <div v-if="currentTab === 'admin'" class="p-4">
            <AdminPanel
              :key="linkKeys.admin"
              :initial-section="adminLink.section"
              @section-changed="onAdminSection"
            />
          </div>

          <!-- Live Match -->
          <div v-if="currentTab === 'live'" class="live-tab-content">
            <!-- Match Picker (if multiple live matches and none selected) -->
            <div
              v-if="liveMatches.length > 1 && !selectedLiveMatchId"
              class="p-4"
            >
              <h2 class="text-xl font-bold mb-4">Live Matches</h2>
              <div class="space-y-3">
                <button
                  v-for="match in liveMatches"
                  :key="match.match_id"
                  @click="selectLiveMatch(match.match_id)"
                  class="w-full p-4 bg-gray-50 hover:bg-gray-100 rounded-lg text-left border border-gray-200"
                >
                  <div class="flex justify-between items-center">
                    <div>
                      <span class="font-semibold">{{
                        match.home_team_name
                      }}</span>
                      <span class="text-gray-500 mx-2">vs</span>
                      <span class="font-semibold">{{
                        match.away_team_name
                      }}</span>
                    </div>
                    <div class="text-lg font-bold">
                      {{ match.home_score ?? 0 }} - {{ match.away_score ?? 0 }}
                    </div>
                  </div>
                </button>
              </div>
            </div>

            <!-- Live Match View -->
            <LiveMatchView
              v-else-if="selectedLiveMatchId"
              :match-id="selectedLiveMatchId"
              @back="handleLiveMatchBack"
            />

            <!-- No live matches fallback -->
            <div
              v-else-if="liveMatches.length === 0"
              class="p-8 text-center text-gray-500"
            >
              <p>No live matches at the moment.</p>
            </div>
          </div>
        </div>
      </div>

      <!-- Version Footer -->
      <VersionFooter @open-whats-new="showWhatsNew = true" />
    </div>

    <!-- What's New (changelog) overlay, launched from the footer version -->
    <WhatsNewView v-if="showWhatsNew" @close="showWhatsNew = false" />
    <ManagerRolesView
      v-if="managerRoles.isOpen.value && authStore.state.session"
      @close="managerRoles.close()"
    />
  </div>
</template>

<script>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { openMatch, tabPath } from './router';
import {
  fixturesQuery,
  myClubLocation,
  namesFixtures,
  namesTable,
  readFixturesQuery,
  readMyClubRoute,
  readTableQuery,
  tableQuery,
  teamFixturesQuery,
} from './utils/filterQuery';
import { storeReturnPath, takeReturnPath } from './router/returnPath';
import {
  OPEN_NOTIFICATION_SETTINGS,
  scrollToNotificationsCard,
} from './utils/notificationSettings';
import { lazyView } from './utils/lazyView';
import { hasAnyRole, TEAM_PAGE_ROLES, liveMatchesQuery } from './utils/roles';
import { useAuthStore } from './stores/auth';
import { useAdminAttentionCounts } from './composables/useAdminAttentionCounts';
import { useTournamentAnnouncements } from './composables/useTournamentAnnouncements';
import { useManagerRolesPage } from './composables/useManagerRolesPage';
import { useBlockedUsers } from './composables/useBlockedUsers';
import { getApiBaseUrl } from './config/api';
import { parseRankingQuery, rankingPath } from './utils/rankingRoute';
import { recordPageView } from './faro';
import { isOAuthConsentPath } from './utils/oauthConsent';

// Eagerly loaded: initial-paint view (LeagueTable is the default tab) and the
// always-mounted chrome (nav, footer, indicators, login screen). These belong
// in the initial bundle so first paint has no async waterfall.
import LeagueTable from './components/LeagueTable.vue';
import LandingPreview from './components/LandingPreview.vue';
import AuthNav from './components/AuthNav.vue';
import LoginForm from './components/LoginForm.vue';
import InviteRequestForm from './components/InviteRequestForm.vue';
import VersionFooter from './components/VersionFooter.vue';
import InstallBanner from './components/InstallBanner.vue';
import NotificationSetupGuide from './components/notifications/NotificationSetupGuide.vue';
import { useNotificationSetup } from './composables/useNotificationSetup';
import { isTouchDevice } from './utils/pwa';
import OfflineIndicator from './components/OfflineIndicator.vue';
import UpdateAvailablePrompt from './components/UpdateAvailablePrompt.vue';

// Lazily loaded (SB-122): every view that lives behind a tab `v-if` and isn't
// shown on first paint. Each becomes its own chunk, fetched only when its tab
// is opened — keeps the initial bundle (and TTI) small. TournamentMatchCenter
// pulls the heavy bracket components, so this is the biggest single win.
//
// lazyView (SB-439) rather than a bare defineAsyncComponent: on a failed chunk
// fetch — routine for tabs left open across a deploy — the bare version renders
// nothing at all, leaving a blank pane under a working nav.
const MatchForm = lazyView(
  () => import('./components/MatchForm.vue'),
  'MatchForm'
);
const MatchesView = lazyView(
  () => import('./components/MatchesView.vue'),
  'MatchesView'
);
const MatchDetailView = lazyView(
  () => import('./components/MatchDetailView.vue'),
  'MatchDetailView'
);

// Small and needed the moment any modal opens; not worth a lazy chunk.
import ModalOverlay from './components/ui/ModalOverlay.vue';
const ForgotPasswordForm = lazyView(
  () => import('./components/ForgotPasswordForm.vue'),
  'ForgotPasswordForm'
);
const ResetPasswordForm = lazyView(
  () => import('./components/ResetPasswordForm.vue'),
  'ResetPasswordForm'
);
const ProfileRouter = lazyView(
  () => import('./components/ProfileRouter.vue'),
  'ProfileRouter'
);
const TeamRosterRouter = lazyView(
  () => import('./components/profiles/TeamRosterRouter.vue'),
  'TeamRosterRouter'
);
const AdminPanel = lazyView(
  () => import('./components/AdminPanel.vue'),
  'AdminPanel'
);
const TournamentMatchCenter = lazyView(
  () => import('./components/TournamentMatchCenter.vue'),
  'TournamentMatchCenter'
);
const RankingView = lazyView(
  () => import('./components/ranking/RankingView.vue'),
  'RankingView'
);
const QoPStandings = lazyView(
  () => import('./components/QoPStandings.vue'),
  'QoPStandings'
);
const WhatsNewView = lazyView(
  () => import('./components/WhatsNewView.vue'),
  'WhatsNewView'
);
const ManagerRolesView = lazyView(
  () => import('./components/ManagerRolesView.vue'),
  'ManagerRolesView'
);
const PrivacyPolicy = lazyView(
  () => import('./components/PrivacyPolicy.vue'),
  'PrivacyPolicy'
);
const OAuthConsent = lazyView(
  () => import('./components/OAuthConsent.vue'),
  'OAuthConsent'
);
const AiChat = lazyView(() => import('./components/ai/AiChat.vue'), 'AiChat');
const LiveMatchView = lazyView(
  () => import('./components/live').then(m => m.LiveMatchView),
  'LiveMatchView'
);

export default {
  name: 'App',
  components: {
    InviteRequestForm,
    MatchForm,
    LeagueTable,
    LandingPreview,
    MatchesView,
    MatchDetailView,
    ModalOverlay,
    AuthNav,
    LoginForm,
    ForgotPasswordForm,
    ResetPasswordForm,
    ProfileRouter,
    TeamRosterRouter,
    AdminPanel,
    TournamentMatchCenter,
    RankingView,
    QoPStandings,
    VersionFooter,
    WhatsNewView,
    ManagerRolesView,
    LiveMatchView,
    AiChat,
    PrivacyPolicy,
    OAuthConsent,
    InstallBanner,
    NotificationSetupGuide,
    OfflineIndicator,
    UpdateAvailablePrompt,
  },
  setup() {
    const authStore = useAuthStore();
    const adminAttention = useAdminAttentionCounts();
    const tournamentAnnouncements = useTournamentAnnouncements();
    const blockedUsers = useBlockedUsers();
    const notificationSetup = useNotificationSetup();
    // The open tab is the route's (SB-2168). Assigning `currentTab` pushes
    // that tab's route, so Back / Forward / refresh follow every tab change.
    // A tab this user cannot see (a typed /admin, /chat before the AI check
    // says yes, /live with nothing live) shows the Table instead.
    const route = useRoute();
    const router = useRouter();
    // A page drawn over a tab (a match's details) keeps the tab it was
    // opened from underneath; loaded directly, that is the Table.
    const backgroundTab = ref('table');
    watch(
      () => route.meta.tab,
      tab => {
        if (tab) backgroundTab.value = tab;
      },
      { immediate: true }
    );
    const routeTab = computed(() => route.meta.tab ?? backgroundTab.value);
    const currentTab = computed({
      get: () => {
        const tab = routeTab.value;
        if (tab === 'table') return tab;
        return availableTabs.value.some(t => t.id === tab) ? tab : 'table';
      },
      set: tab => {
        // By route name, so a tab clicked under a match closes the match.
        if (route.name !== tab) router.push(tabPath(tab));
      },
    });
    // /privacy is the one public page (SB-1310). Nothing on the web links to
    // it (SB-1328); the iOS app and App Store listing open it directly, so
    // reaching it is always a full page load.
    const isPrivacyPage = /^\/privacy\/?$/.test(window.location.pathname);
    const isOAuthConsentPage = isOAuthConsentPath(window.location.pathname);
    // MT AI chat (SB-1500): the tab is listed only when the backend says the
    // feature is enabled for this deployment.
    const aiChatEnabled = ref(false);
    // The match at /matches/:id (SB-2171); old ?matchId= links redirect
    // there (router/index.js). Works for any match status, incl. completed.
    // Signed out, nothing about the match renders or is fetched (invite-only,
    // SB-1768): the sign-in check asks for a login and keeps the address.
    const openMatchId = computed(() =>
      route.name === 'match' && authStore.isAuthenticated.value
        ? Number(route.params.id)
        : null
    );
    // What the opener put in the history entry (openMatch): share sheet,
    // Match of the Week, the Back label. Read again on every navigation.
    const matchState = computed(() => {
      if (!openMatchId.value) return {};
      return router.options.history.state || {};
    });
    // Back to where it was opened from; opened directly, to the tab below.
    const closeMatch = () => {
      if (router.options.history.state?.back) router.back();
      else router.replace(tabPath(backgroundTab.value));
    };
    // "What's New" changelog overlay, opened from the footer version.
    const showWhatsNew = ref(false);
    const managerRoles = useManagerRolesPage();
    const showLoginModal = ref(false);
    const showForgotPassword = ref(false);
    const resetToken = ref(null);
    const showInviteRequestModal = ref(false);

    // Live match state
    const liveMatches = ref([]);
    // /live/<match id> (SB-2173). A bare /live with one match live shows that
    // match; with several, the picker.
    const selectedLiveMatchId = computed(() => {
      if (route.name !== 'live') return null;
      if (route.params.matchId) return Number(route.params.matchId);
      return liveMatches.value.length === 1
        ? liveMatches.value[0].match_id
        : null;
    });
    let liveMatchPollInterval = null;

    // Fetch live matches for the LIVE tab
    const fetchLiveMatches = async () => {
      if (!authStore.isAuthenticated.value) {
        liveMatches.value = [];
        return;
      }

      try {
        const response = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/matches/live${liveMatchesQuery(authStore.userRole.value)}`
        );
        if (Array.isArray(response)) {
          liveMatches.value = response;
        }
      } catch (error) {
        console.error('Error fetching live matches:', error);
      }
    };

    // Start/stop live match polling
    const startLiveMatchPolling = () => {
      if (liveMatchPollInterval) return;
      fetchLiveMatches(); // Fetch immediately
      liveMatchPollInterval = setInterval(fetchLiveMatches, 30000); // Poll every 30s
    };

    const stopLiveMatchPolling = () => {
      if (liveMatchPollInterval) {
        clearInterval(liveMatchPollInterval);
        liveMatchPollInterval = null;
      }
    };

    // Computed: has live matches
    const hasLiveMatches = computed(() => liveMatches.value.length > 0);

    // Define all possible tabs
    const allTabs = [
      { id: 'table', name: 'Table', requiresAuth: true },
      { id: 'scores', name: 'Fixtures', requiresAuth: true },
      { id: 'match-center', name: 'Tournaments', requiresAuth: true },
      { id: 'ranking', name: 'Rating', requiresAuth: true },
      // Hidden pending a rethink (SB-1226). May return as an opt-in profile
      // switch for users following U13/U15 MLS Next Homegrown teams.
      { id: 'qop', name: 'QoP', requiresAuth: true, hidden: true },
      {
        id: 'add-match',
        name: 'Add Fixture',
        requiresAuth: true,
        requiresRole: ['admin', 'club_manager', 'team-manager'],
      },
      {
        id: 'my-club',
        name: 'My Club',
        requiresAuth: true,
        // Everyone with a stake in a squad, not just its players (SB-668).
        // Shared with TeamRosterRouter so the tab and the page cannot disagree.
        requiresRole: TEAM_PAGE_ROLES,
      },
      {
        id: 'admin',
        name: 'Admin',
        requiresAuth: true,
        requiresRole: ['admin', 'club_manager'],
      },
      {
        id: 'chat',
        name: 'Ask',
        requiresAuth: true,
        requiresAiChat: true,
        isBeta: true,
      },
      { id: 'profile', name: 'Profile', requiresAuth: true },
    ];

    // Computed property for available tabs based on user's auth status and role
    const availableTabs = computed(() => {
      const userRole = authStore.userRole.value;

      let tabs = allTabs
        .filter(tab => {
          if (tab.hidden) return false;
          if (tab.requiresAiChat && !aiChatEnabled.value) return false;

          // Always show public tabs
          if (!tab.requiresAuth) return true;

          // Don't show auth-required tabs if user is not authenticated
          if (!authStore.isAuthenticated.value) return false;

          // Check role requirements. Roles are stored in both spellings —
          // user_profiles permits club-fan and club_fan, team-manager and
          // team_manager, and so on — so an exact match silently excludes real
          // users depending on which invite created them (SB-668).
          if (tab.requiresRole) {
            return hasAnyRole(tab.requiresRole, userRole);
          }

          return true;
        })
        .map(tab => {
          // Rename "Admin" tab to "Manage Club" for club managers
          if (tab.id === 'admin' && userRole === 'club_manager') {
            return { ...tab, name: 'Manage Club' };
          }
          return tab;
        });

      // Add LIVE tab at the beginning if there are live matches
      if (hasLiveMatches.value && authStore.isAuthenticated.value) {
        tabs = [{ id: 'live', name: 'LIVE', isLive: true }, ...tabs];
      }

      return tabs;
    });

    const closeModal = () => {
      showLoginModal.value = false;
      showForgotPassword.value = false;
      resetToken.value = null;
    };

    // The one sign-in check (SB-2169). A signed-out visitor on any page that
    // needs a login sees the landing page and the login prompt; nothing on
    // the page renders or is fetched (its tab is not available signed out).
    // The address stays as it is, so a password sign-in lands right there,
    // and it is stored for Google's round trip through /auth/callback.
    const askToSignIn = () => {
      if (authStore.isAuthenticated.value || !route.meta.requiresAuth) return;
      storeReturnPath(route.fullPath);
      showLoginModal.value = true;
    };
    // Back / Forward onto such a page while signed out asks the same.
    watch(
      () => route.fullPath,
      () => {
        if (!authStore.state.loading) askToSignIn();
      }
    );
    watch(
      () => authStore.isAuthenticated.value,
      (isAuth, wasAuth) => {
        // Signed in where they were: the Google round trip's path is spent.
        if (isAuth && !wasAuth) takeReturnPath(router);
        // Signing out (or a session ending) on such a page goes home.
        if (wasAuth && !isAuth && route.meta.requiresAuth) router.replace('/');
      }
    );

    const handleLoginSuccess = () => {
      showLoginModal.value = false;
    };

    const handleLogout = () => {
      // Reset to public tab if current tab requires auth
      const currentTabData = allTabs.find(t => t.id === currentTab.value);
      if (currentTabData && currentTabData.requiresAuth) {
        currentTab.value = 'table';
      }
    };

    // A profile's jump to the Table or Fixtures, with filters: an address
    // like any other (SB-2172).
    const handleSwitchTab = (tabId, filters = null) => {
      if (tabId === 'table' && filters) {
        router.push({ name: 'table', query: tableQuery(filters) });
      } else if (tabId === 'scores' && filters) {
        const query = teamFixturesQuery(filters);
        if (filters.leagueId) query.league = String(filters.leagueId);
        if (filters.matchTypeId) query.type = String(filters.matchTypeId);
        router.push({ name: 'scores', query });
      } else {
        currentTab.value = tabId;
      }
    };

    // A team's fixtures, opened from the Table, Rating or Leaderboards:
    // `/fixtures?team=…` (SB-2172). Back returns there, scrolled where it was
    // (SB-2154): the router saves the position and scrollBehavior restores
    // it. Team, club, age, season and — from the Table — the competition
    // (SB-2187); never a conference, which would hide fixtures (SB-1116).
    const handleNavigateToTeam = filters =>
      router.push({ name: 'scores', query: teamFixturesQuery(filters) });

    // ── Views whose state is in the address (SB-2172, SB-2173) ──
    // The address wins: App reads it into each view's initial state, and
    // writes what the view shows back. A view is remounted only when a
    // navigation it did not make brings a different address (Back / Forward,
    // a link) — returning from a match over the list keeps the list as it was.
    //
    // Each link is held while another route is on top (a match over the
    // list), so a view left mounted underneath never sees its state change.
    const heldLink = (tab, read) => {
      let last = read({ query: {}, params: {} });
      return computed(() => {
        if (route.meta.tab === tab) last = read(route);
        return last;
      });
    };
    const tableLink = heldLink('table', r => readTableQuery(r.query));
    const fixturesLink = heldLink('scores', r => readFixturesQuery(r.query));
    // /rating?age=&league= (Leaderboards, SB-1933), /rating/power?age=&team=
    // (Power Rating, SB-2173); old /ranking links redirect (SB-2152). The
    // panels ignore values they lack.
    const rankingLink = heldLink('ranking', r => ({
      ...parseRankingQuery(`?${new URLSearchParams(r.query)}`),
      view: r.params.view === 'power' ? 'power-rating' : 'leaderboards',
    }));
    // /admin/<section> (SB-2173).
    const adminLink = heldLink('admin', r => ({
      section: r.params.section || null,
    }));

    const OWNED_TABS = ['table', 'scores', 'ranking', 'admin'];
    const linkKeys = ref(Object.fromEntries(OWNED_TABS.map(t => [t, 0])));
    const shownAddress = {};
    const stopOwnedNav = router.afterEach(to => {
      const tab = to.meta.tab;
      if (!OWNED_TABS.includes(tab) || to.fullPath === shownAddress[tab]) {
        return;
      }
      shownAddress[tab] = to.fullPath;
      linkKeys.value = { ...linkKeys.value, [tab]: linkKeys.value[tab] + 1 };
    });
    onUnmounted(stopOwnedNav);

    // A view's own navigation: recorded first, so it does not remount it.
    // `replace` for a filter (no history entry per click), `push` for a
    // different screen (a sub-tab, an admin section), so Back returns.
    const navigateOwn = (tab, location, method = 'replace') => {
      if (route.meta.tab !== tab) return;
      const target = router.resolve(location);
      if (target.fullPath === route.fullPath) return;
      shownAddress[tab] = target.fullPath;
      router[method](target.fullPath);
    };
    const onTableFilters = filters =>
      navigateOwn('table', { path: '/', query: tableQuery(filters) });
    const onFixturesFilters = filters =>
      navigateOwn('scores', {
        path: '/fixtures',
        query: fixturesQuery(filters),
      });

    const ratingPathFor = ({ view, ageGroup, league, team }) =>
      view === 'power-rating'
        ? rankingPath({ view: 'power', ageGroup, team })
        : rankingPath({ ageGroup, league });
    // A sub-tab is a screen: pushed, carrying the age group across.
    const onRankingView = view =>
      navigateOwn(
        'ranking',
        ratingPathFor({ view, ageGroup: rankingLink.value.ageGroup }),
        'push'
      );
    // The panel says which view it is. A new sub-tab's panel reports before
    // the push for it has landed: held until the address is that view's.
    let pendingRating = null;
    const onRankingFilters = filters => {
      if (filters.view !== rankingLink.value.view) {
        pendingRating = filters;
        return;
      }
      pendingRating = null;
      navigateOwn('ranking', ratingPathFor(filters));
    };
    watch(
      () => rankingLink.value.view,
      view => {
        if (pendingRating?.view === view) onRankingFilters(pendingRating);
      }
    );

    // The section a visit opens on (a bare /admin, or one this role cannot
    // see) corrects the address; a section clicked after that is a new entry.
    const onAdminSection = (section, opening) =>
      navigateOwn('admin', `/admin/${section}`, opening ? 'replace' : 'push');

    // /my-club/players/<id> (SB-2173). The roster stays mounted underneath,
    // so this needs no remount: the page follows the param.
    const playerId = computed(() =>
      route.name === 'my-club-player' ? String(route.params.playerId) : null
    );
    const onPlayerChanged = id => {
      if (id) {
        if (playerId.value !== id) router.push(`/my-club/players/${id}`);
      } else if (playerId.value) {
        if (router.options.history.state?.back) router.back();
        else router.replace(myClubLocation(myClubLink.value));
      }
    };
    // /my-club[/golden-boot|/pitch]?team=&age= (SB-2222). Held under a player's page
    // as well as a match, so Back finds the same team. No remount: the page
    // follows its props.
    let lastMyClub = readMyClubRoute({});
    const myClubLink = computed(() => {
      if (route.name === 'my-club') lastMyClub = readMyClubRoute(route);
      return lastMyClub;
    });
    // Another tab is a screen (pushed); a team or age group is a filter.
    const onMyClubNavigate = to => {
      if (route.name !== 'my-club') return;
      const method = to.view === myClubLink.value.view ? 'replace' : 'push';
      router[method](myClubLocation(to));
    };

    // Watch for tab changes and record page views. The address is the
    // route's own (SB-2168); nothing here writes the URL any more.
    watch(currentTab, newTab => {
      recordPageView(newTab, {
        authenticated: authStore.isAuthenticated.value ? 'true' : 'false',
        user_role: authStore.userRole.value || 'anonymous',
      });
    });

    // Initialize auth on app start
    onMounted(async () => {
      // For testing - uncomment the next line to force logout on each page load
      // authStore.forceLogout()

      // Check for OAuth callback (tokens in URL hash from Supabase redirect)
      const hashParams = new URLSearchParams(window.location.hash.substring(1));
      const accessToken = hashParams.get('access_token');

      if (accessToken) {
        // This is an OAuth callback - handle it
        console.log('OAuth callback detected, processing...');
        // Taken first: signing in clears it (the watcher below).
        const returnPath = takeReturnPath(router);
        const result = await authStore.handleOAuthCallback();
        if (result.success) {
          if (returnPath && isOAuthConsentPath(returnPath.split('?')[0])) {
            // Signed in with Google from a connector's consent link (SB-1970):
            // reload there, so the page reads its authorization_id afresh.
            window.location.replace(returnPath);
            return;
          } else if (returnPath) {
            // Back to the address the visitor was going to (SB-2169).
            await router.replace(returnPath);
          } else {
            // Profile after login; the OAuth tokens leave the URL.
            await router.replace(tabPath('profile'));
          }
          console.log('OAuth login successful');
        } else {
          console.error('OAuth callback failed:', result.error);
          // Home even on failure, to clear the callback URL
          await router.replace('/');
        }
      } else {
        // Normal initialization
        await authStore.initialize();
        // A return path is only for the sign-in that set it.
        takeReturnPath(router);
      }

      askToSignIn();

      // Record initial page view after auth initialization
      recordPageView(isPrivacyPage ? 'privacy' : currentTab.value, {
        authenticated: authStore.isAuthenticated.value ? 'true' : 'false',
        user_role: authStore.userRole.value || 'anonymous',
      });

      // Check for invite code in URL - automatically open login modal for signup
      const urlParams = new URLSearchParams(window.location.search);
      const inviteCode = urlParams.get('code');
      if (inviteCode && !authStore.isAuthenticated.value) {
        showLoginModal.value = true;
      }

      // ?reset_token= is one-shot: it leaves the address (through the
      // router, so its history stays its own) and only an invite ?code=
      // stays, for the signup it opens.
      const resetTokenParam = urlParams.get('reset_token');
      if (resetTokenParam) {
        resetToken.value = resetTokenParam;
        showLoginModal.value = true;
        await router.replace({
          path: route.path,
          query: inviteCode ? { code: inviteCode } : {},
        });
      }

      // Start live match polling if authenticated
      if (authStore.isAuthenticated.value) {
        startLiveMatchPolling();
      }
    });

    // Watch for auth changes to start/stop live match polling
    watch(
      () => authStore.isAuthenticated.value,
      isAuth => {
        if (isAuth) {
          startLiveMatchPolling();
        } else {
          stopLiveMatchPolling();
          liveMatches.value = [];
        }
      }
    );

    // First authenticated visit on a phone: offer the notification setup
    // guide once. On iPhone the install step is a hard prerequisite for push
    // and there is no way for the user to discover that on their own — Apple
    // exposes no install API, so nothing can prompt them but us (SB-810).
    //
    // Gated on shouldPromptUnprompted, which needs the follows list loaded
    // before it can tell "brand new" from "already set up", and which respects
    // a previous "not now" for 30 days.
    watch(
      () => authStore.isAuthenticated.value,
      async isAuth => {
        if (!isAuth) return;
        if (!isTouchDevice()) return;
        await notificationSetup.ensureFollowsLoaded();
        if (notificationSetup.shouldPromptUnprompted.value) {
          notificationSetup.open('first-login');
        }
      },
      { immediate: true }
    );

    // Start/stop admin attention-counts polling tied to admin status.
    // When a user logs in as admin (or already-admin auth resolves on app
    // boot), kick off the 60s poll; when they log out or lose admin
    // role, stop. Composable handles the auth check + best-effort errors.
    watch(
      () => authStore.isAdmin.value,
      isAdmin => {
        if (isAdmin) {
          adminAttention.startPolling();
        } else {
          adminAttention.stopPolling();
        }
      },
      { immediate: true }
    );

    // Tournaments tab "new announcement" dot (SB-1797). The tabs exist only
    // when signed in, so the list is fetched then — once per app load.
    // Opening the tab marks every current announcement seen, including when
    // the list arrives after the tab is already open (a /tournaments link).
    watch(
      () => authStore.isAuthenticated.value,
      isAuth => {
        if (isAuth) tournamentAnnouncements.load();
      },
      { immediate: true }
    );
    watch(
      [currentTab, tournamentAnnouncements.hasUnseen],
      ([tab, unseen]) => {
        if (tab === 'match-center' && unseen) {
          tournamentAnnouncements.markSeen();
        }
      },
      { immediate: true }
    );

    // MT AI chat (SB-1500): ask whether it is on whenever someone signs in.
    // Any failure leaves it off — the tab is an extra, never a blocker.
    const loadAiChatStatus = async () => {
      try {
        const status = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/ai/status`
        );
        aiChatEnabled.value =
          status?.enabled === true && status?.web_chat === true;
      } catch {
        aiChatEnabled.value = false;
      }
    };
    watch(
      () => authStore.isAuthenticated.value,
      isAuth => {
        if (isAuth) {
          loadAiChatStatus();
        } else {
          aiChatEnabled.value = false;
        }
      },
      { immediate: true }
    );

    // Live chat blocks (SB-1324): load them for whoever signs in, drop them on
    // sign-out, so realtime chat from a blocked user is hidden from the start.
    watch(
      () => authStore.state.user?.id,
      userId => {
        if (userId) {
          blockedUsers.load();
        } else {
          blockedUsers.clear();
        }
      },
      { immediate: true }
    );

    // SB-1921: "Notification settings" links on the match and tournament
    // pages. Close an open match, show Profile, scroll to Notifications.
    const onOpenNotificationSettings = () => {
      currentTab.value = 'profile';
      scrollToNotificationsCard();
    };
    onMounted(() =>
      window.addEventListener(
        OPEN_NOTIFICATION_SETTINGS,
        onOpenNotificationSettings
      )
    );
    onUnmounted(() =>
      window.removeEventListener(
        OPEN_NOTIFICATION_SETTINGS,
        onOpenNotificationSettings
      )
    );

    // Cleanup on unmount
    onUnmounted(() => {
      stopLiveMatchPolling();
      adminAttention.stopPolling();
    });

    // The LIVE tab: /live, which shows the one live match or the picker.
    const handleLiveTabClick = () => {
      if (route.name !== 'live') router.push(tabPath('live'));
    };

    // Picking a match from the picker is a new entry: Back returns to it.
    const selectLiveMatch = matchId => {
      router.push(`/live/${matchId}`);
    };

    // Back from a live match: the picker when there are several, else the
    // Fixtures tab.
    const handleLiveMatchBack = () => {
      if (liveMatches.value.length > 1) {
        if (route.params.matchId && router.options.history.state?.back) {
          router.back();
        } else {
          router.push(tabPath('live'));
        }
      } else {
        currentTab.value = 'scores';
      }
    };

    return {
      authStore,
      adminAttention,
      tournamentAnnouncements,
      currentTab,
      isPrivacyPage,
      isOAuthConsentPage,
      openMatchId,
      openMatch,
      router,
      myClubLink,
      onMyClubNavigate,
      matchState,
      closeMatch,
      showWhatsNew,
      managerRoles,
      tableLink,
      fixturesLink,
      linkKeys,
      namesTable,
      namesFixtures,
      onTableFilters,
      onFixturesFilters,
      rankingLink,
      adminLink,
      playerId,
      onRankingView,
      onRankingFilters,
      onAdminSection,
      onPlayerChanged,
      availableTabs,
      showLoginModal,
      showForgotPassword,
      resetToken,
      showInviteRequestModal,
      closeModal,
      handleLoginSuccess,
      handleLogout,
      handleSwitchTab,
      handleNavigateToTeam,
      // Live match
      liveMatches,
      selectedLiveMatchId,
      hasLiveMatches,
      handleLiveTabClick,
      selectLiveMatch,
      handleLiveMatchBack,
    };
  },
};
</script>

<style>
/* Modal styles */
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
  position: relative;
  background: rgb(var(--color-card));
  border-radius: 12px;
  max-width: 460px;
  width: 90%;
  max-height: 90vh;
  overflow-y: auto;
  overflow-x: hidden;
}

.modal-close {
  position: absolute;
  top: 10px;
  right: 15px;
  background: none;
  border: none;
  font-size: 24px;
  cursor: pointer;
  color: rgb(var(--color-fg-muted));
  z-index: 1;
}

.modal-close:hover {
  color: rgb(var(--color-fg));
}

/* Loading styles */
.loading-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 3rem;
}

.loading-spinner {
  width: 40px;
  height: 40px;
  border: 4px solid #e2e8f0;
  border-top: 4px solid #2563eb;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin-bottom: 1rem;
}

@keyframes spin {
  0% {
    transform: rotate(0deg);
  }
  100% {
    transform: rotate(360deg);
  }
}

/* Error banner */
.error-banner {
  background-color: #f8d7da;
  color: #721c24;
  padding: 1rem;
  border-radius: 4px;
  margin-bottom: 1rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.error-close {
  background: none;
  border: none;
  font-size: 18px;
  cursor: pointer;
  color: #721c24;
}

/* Auth prompts */
.auth-required,
.permission-denied {
  text-align: center;
  padding: 3rem;
  color: #666;
}

.login-prompt-btn {
  background-color: #2563eb;
  color: white;
  padding: 0.75rem 1.5rem;
  border: none;
  border-radius: 6px;
  font-weight: 600;
  cursor: pointer;
  margin-top: 1rem;
}

.login-prompt-btn:hover {
  background-color: #1d4ed8;
}

/* Live Tab Styles */
.live-tab-pulse {
  animation: livePulse 2s ease-in-out infinite;
}

@keyframes livePulse {
  0%,
  100% {
    background-color: #fee2e2;
  }
  50% {
    background-color: #fecaca;
  }
}

.live-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  background-color: #dc2626;
  border-radius: 50%;
  margin-right: 6px;
  animation: liveDotPulse 1s ease-in-out infinite;
}

@keyframes liveDotPulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.5;
  }
}

/* Tournaments tab: an announcement not yet seen (SB-1797). Accent, not red —
   news, not a problem. */
.announcement-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  margin-right: 6px;
  vertical-align: 1px;
  background-color: #f59e0b; /* accent-400 */
  border-radius: 50%;
  box-shadow: 0 0 0 2px rgba(245, 158, 11, 0.22);
}

.admin-attention-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  margin-left: 6px;
  vertical-align: 1px;
  background-color: #dc2626;
  border-radius: 50%;
  box-shadow: 0 0 0 2px rgba(220, 38, 38, 0.18);
  cursor: help;
}

.beta-badge {
  display: inline-block;
  margin-left: 6px;
  padding: 1px 6px;
  font-size: 0.625rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: #92400e;
  background-color: #fef3c7;
  border: 1px solid #fcd34d;
  border-radius: 9999px;
  vertical-align: middle;
}

.live-tab-content {
  min-height: 400px;
}
</style>
