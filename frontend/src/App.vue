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
    <AppMessages />

    <!-- Navigation -->
    <AuthNav @show-login="showLoginModal = true" @logout="handleLogout" />

    <!-- Login Modal -->
    <ModalOverlay
      v-if="showLoginModal"
      label="Sign in"
      align="center"
      max-width="max-w-[460px]"
      @close="closeModal"
    >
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
    </ModalOverlay>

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
        class="flex flex-col items-center p-12 text-fg-muted"
        role="status"
      >
        <div
          class="mb-4 h-10 w-10 animate-spin rounded-full border-4 border-line border-t-brand-400"
        ></div>
        <p>Loading...</p>
      </div>

      <!-- Auth Error Display -->
      <AppNotice
        v-if="authStore.state.error"
        class="mb-4 flex items-center justify-between gap-3"
      >
        <p>{{ authStore.state.error }}</p>
        <button
          type="button"
          class="h-11 w-11 shrink-0 text-lg"
          aria-label="Dismiss"
          @click="authStore.clearError()"
        >
          ×
        </button>
      </AppNotice>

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
                  class="bg-white text-brand-700 px-8 py-3 rounded-lg font-semibold hover:bg-slate-100 transition-colors text-base shadow-xs"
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
        <ModalOverlay
          v-if="showInviteRequestModal"
          label="Request Invite"
          align="center"
          max-width="max-w-[460px]"
          @close="showInviteRequestModal = false"
        >
          <div class="p-6">
            <h3 class="mb-2 text-xl font-bold text-fg">Request Invite</h3>
            <p class="mb-5 text-fg-muted">
              Missing Table is currently invite-only. Please provide your
              information and we'll reach out when spots are available.
            </p>
            <InviteRequestForm @cancel="showInviteRequestModal = false" />
          </div>
        </ModalOverlay>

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
          class="bg-card rounded-xl shadow-xs ring-1 ring-line overflow-clip"
        >
          <MainTabs
            :tabs="availableTabs"
            :current="currentTab"
            :has-announcement="tournamentAnnouncements.hasUnseen.value"
            :attention="authStore.isAdmin.value ? adminAttention : null"
            @select="
              id => (id === 'live' ? handleLiveTabClick() : (currentTab = id))
            "
          />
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
            <MatchForm />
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
          <div v-if="currentTab === 'live'" class="min-h-[400px]">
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
                  class="w-full rounded-lg border border-line bg-surface-alt p-4 text-left hover:bg-line"
                >
                  <div class="flex justify-between items-center">
                    <div>
                      <span class="font-semibold">{{
                        match.home_team_name
                      }}</span>
                      <span class="mx-2 text-fg-muted">vs</span>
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
            <div v-else-if="liveMatches.length === 0" class="p-4">
              <EmptyState>No live matches at the moment.</EmptyState>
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

<script setup>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { openMatch, tabPath } from './router';
import {
  namesFixtures,
  namesTable,
  tableQuery,
  teamFixturesQuery,
} from './utils/filterQuery';
import { storeReturnPath, takeReturnPath } from './router/returnPath';
import {
  OPEN_NOTIFICATION_SETTINGS,
  scrollToNotificationsCard,
} from './utils/notificationSettings';
import { lazyView } from './utils/lazyView';
import { needsLogin, visibleTabs } from './utils/mainTabs';
import { useAuthStore } from './stores/auth';
import { useLiveMatches } from './composables/useLiveMatches';
import { useViewAddresses } from './composables/useViewAddresses';
import { useAdminAttentionCounts } from './composables/useAdminAttentionCounts';
import { useTournamentAnnouncements } from './composables/useTournamentAnnouncements';
import { useManagerRolesPage } from './composables/useManagerRolesPage';
import { useBlockedUsers } from './composables/useBlockedUsers';
import { getApiBaseUrl } from './config/api';
import { recordPageView } from './faro';
import { isOAuthConsentPath } from './utils/oauthConsent';

// Eagerly loaded: initial-paint view (LeagueTable is the default tab) and the
// always-mounted chrome (nav, footer, indicators, login screen). These belong
// in the initial bundle so first paint has no async waterfall.
import LeagueTable from './components/LeagueTable.vue';
import LandingPreview from './components/LandingPreview.vue';
import AuthNav from './components/AuthNav.vue';
import MainTabs from './components/MainTabs.vue';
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
import AppMessages from './components/ui/AppMessages.vue';
import AppNotice from './components/ui/AppNotice.vue';
import EmptyState from './components/ui/EmptyState.vue';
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

const {
  liveMatches,
  selectedLiveMatchId,
  handleLiveTabClick,
  selectLiveMatch,
  handleLiveMatchBack,
} = useLiveMatches();
const availableTabs = computed(() =>
  visibleTabs({
    isAuthenticated: authStore.isAuthenticated.value,
    role: authStore.userRole.value,
    aiChat: aiChatEnabled.value,
    hasLive: liveMatches.value.length > 0,
  })
);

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
  if (needsLogin(currentTab.value)) currentTab.value = 'table';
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

const {
  tableLink,
  fixturesLink,
  rankingLink,
  adminLink,
  linkKeys,
  onTableFilters,
  onFixturesFilters,
  onRankingView,
  onRankingFilters,
  onAdminSection,
  playerId,
  onPlayerChanged,
  myClubLink,
  onMyClubNavigate,
} = useViewAddresses();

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
});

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
    aiChatEnabled.value = status?.enabled === true && status?.web_chat === true;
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
  adminAttention.stopPolling();
});
</script>

<style>
/* The hand-made dialogs that are left take these as their base (SB-2249).
   Goes when the last of them moves to ModalOverlay. */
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
</style>
