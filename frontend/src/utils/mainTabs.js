import { hasAnyRole, TEAM_PAGE_ROLES } from './roles';

/** The site's tabs, in order. */
export const MAIN_TABS = [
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

export const needsLogin = id =>
  MAIN_TABS.some(tab => tab.id === id && tab.requiresAuth);

/**
 * The tabs one user gets. Roles are stored in both spellings — user_profiles
 * permits club-fan and club_fan, team-manager and team_manager, and so on — so
 * an exact match silently excludes real users depending on which invite created
 * them (SB-668).
 */
export const visibleTabs = ({ isAuthenticated, role, aiChat, hasLive }) => {
  const tabs = MAIN_TABS.filter(tab => {
    if (tab.hidden) return false;
    if (tab.requiresAiChat && !aiChat) return false;
    if (!tab.requiresAuth) return true;
    if (!isAuthenticated) return false;
    return !tab.requiresRole || hasAnyRole(tab.requiresRole, role);
  }).map(tab =>
    tab.id === 'admin' && role === 'club_manager'
      ? { ...tab, name: 'Manage Club' }
      : tab
  );
  return hasLive && isAuthenticated
    ? [{ id: 'live', name: 'LIVE', isLive: true }, ...tabs]
    : tabs;
};
