import { computed, onUnmounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import {
  fixturesQuery,
  myClubLocation,
  readFixturesQuery,
  readMyClubRoute,
  readTableQuery,
  tableQuery,
} from '@/utils/filterQuery';
import { parseRankingQuery, rankingPath } from '@/utils/rankingRoute';

/** Reads each tab's state from its address, and writes it back. */
export function useViewAddresses() {
  const route = useRoute();
  const router = useRouter();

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

  return {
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
  };
}
