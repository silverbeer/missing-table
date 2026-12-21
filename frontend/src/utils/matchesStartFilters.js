/**
 * Which filters the Matches tab opens on (SB-2281).
 *
 * Seven filters (age group, season, view, club, team, divisions, competition)
 * can each come from four places, and the first that applies wins:
 *
 *   1. the address — a shared link, or a click from the Table or a profile
 *   2. what this viewer last had (filter memory, SB-1112)
 *   3. the viewer's profile — preferred age group, then their team's
 *      (SB-599, SB-1286)
 *   4. the defaults the component mounts with
 *
 * MatchesView used to decide all of that inline in onMounted, as assignments
 * between awaits. These functions make the same decisions from plain values so
 * each rule can be tested; the component keeps the fetches and their order and
 * applies what comes back.
 *
 * Start-up runs in three steps, because each needs data the one before loads:
 *
 *   earlyFilters  — before any fetch, from the profile alone
 *   startFilters  — once age groups, seasons, clubs, teams and leagues are in
 *   rowFilters    — once the matches are in, since divisions and competitions
 *                   are read off the rows
 *
 * Each returns only the filters it decides. A key that is absent means "leave
 * it as it is" — fetchTeams auto-selects a team, for one, and that must stand
 * unless a rule says otherwise.
 */

import { keepKnownIds, knownId } from '../composables/useFilterMemory';
import { pickDefaultAgeGroupId } from './defaultAgeGroup';
import { teamDivisions } from './teamDivisions';

/**
 * The address, from MatchesView's props.
 *
 * `matchTypeId` keeps undefined distinct from null: null is "every
 * competition", named on purpose; undefined is "the address says nothing".
 */
export const addressFromProps = props => ({
  filterKey: props.filterKey,
  viewTab: props.initialViewTab,
  ageGroupId: props.initialAgeGroupId,
  seasonId: props.initialSeasonId,
  matchTypeId: props.initialMatchTypeId,
  leagueId: props.initialLeagueId,
  divisionId: props.initialDivisionId,
  divisionIds: props.initialDivisionIds,
  clubId: props.initialClubId,
  teamId: props.initialTeamId,
});

/** Whether the viewer arrived by a link rather than opening the tab. */
const isLinked = address => address.filterKey > 0;

/**
 * Whether the address points at one team's schedule — directly, or by club,
 * league or conference as a profile's link does.
 */
const namesSchedule = address =>
  !!(
    address.teamId ||
    address.clubId ||
    address.leagueId ||
    address.divisionId
  );

/**
 * Whether filter memory is read at all.
 *
 * A link to a team's schedule means that schedule, not where the viewer was
 * last (SB-1112). Any other address only overrides the filters it names, and
 * memory fills in the rest (SB-2172).
 */
export const readsMemory = address =>
  !(isLinked(address) && namesSchedule(address));

/** Which filters the address names, so memory leaves those alone. */
export const namedFilters = address => {
  const linked = isLinked(address);
  return {
    ageGroupId: linked && address.ageGroupId != null,
    seasonId: linked && address.seasonId != null,
    viewTab: linked && !!address.viewTab,
    divisionIds: linked && address.divisionIds != null,
    matchTypeId: linked && address.matchTypeId !== undefined,
  };
};

/**
 * Before any fetch.
 *
 * The viewer's own age group goes in first so the team and league
 * auto-selection resolve against it rather than the U14 fallback (SB-599):
 * their preference, then their team's (SB-1286). It is checked against the
 * real list in startFilters, once that has loaded.
 *
 * Their club goes in now too, so the club watcher cannot clear the team that
 * fetchTeams is about to auto-select.
 */
export const earlyFilters = ({ address, profile }) => {
  const patch = {};
  const early = profile.preferredAgeGroupId ?? profile.teamAgeGroupId;
  if (early && !address.ageGroupId) patch.ageGroupId = early;
  if (profile.clubId) patch.clubId = profile.clubId;
  return patch;
};

/**
 * The team a link means: its own id if it gives one, otherwise the club's
 * team in that league (and conference, when given) at this age group. A club
 * can field more than one team at an age group, which is why the conference
 * still counts here even though it is never applied as a filter (SB-1116).
 */
const resolveTeam = ({ address, clubId, ageGroupId, teams }) => {
  let team = null;
  if (address.teamId) {
    team = teams.find(t => Number(t.id) === Number(address.teamId));
  }
  if (!team && clubId && address.leagueId) {
    team = teams.find(t => {
      if (Number(t.club_id) !== Number(clubId)) return false;
      return teamDivisions(t, ageGroupId).some(
        division =>
          Number(division.league_id) === Number(address.leagueId) &&
          (!address.divisionId ||
            Number(division.id) === Number(address.divisionId))
      );
    });
  }
  return team || null;
};

/**
 * Once the lists are in, before the match fetch.
 *
 * `current` is what the filters hold at this moment — the early picks, a
 * team fetchTeams auto-selected, or a profile that landed while the lists
 * loaded. `saved` is the loaded memory, or null when there is none or
 * readsMemory says not to look.
 *
 * Returns the filters to set. `ageGroupTouched` tells the component a
 * remembered age group was applied, so the late-profile watcher does not
 * yank it back to the viewer's own a beat later.
 */
export const startFilters = ({
  address,
  saved,
  profile,
  current,
  ageGroups,
  seasons,
  clubs,
  teams,
}) => {
  const patch = {};
  let ageGroupId = current.ageGroupId;
  let clubId = current.clubId;

  // A preference is stored without a foreign key, so it can name an age group
  // that is gone. Fall through to the next rung rather than leave the
  // dropdown on something it cannot show (SB-1286).
  if (!address.ageGroupId && !ageGroups.some(ag => ag.id === ageGroupId)) {
    const pick = pickDefaultAgeGroupId({
      preferred: profile.preferredAgeGroupId,
      team: profile.teamAgeGroupId,
      ageGroups,
    });
    if (pick !== null) ageGroupId = patch.ageGroupId = pick;
  }

  if (isLinked(address)) {
    // The address's view; a link to a team's schedule opens My Club.
    if (address.viewTab) patch.viewTab = address.viewTab;
    else if (namesSchedule(address)) patch.viewTab = 'myclub';

    if (address.ageGroupId) ageGroupId = patch.ageGroupId = address.ageGroupId;
    if (address.seasonId) patch.seasonId = address.seasonId;
    if (address.matchTypeId !== undefined) {
      patch.matchTypeId = address.matchTypeId;
    }
    if (address.leagueId) patch.leagueId = address.leagueId;

    // The conference (divisionId) deliberately does NOT become a filter
    // (SB-1116). It scopes a table; this lands on one team's schedule, which
    // is the same whichever table you came from. Pinning it hid Metropolitan
    // Oval's five Flex fixtures: they sit in another conference, chips are
    // built from the rows that survive the conference filter, and a
    // competition with no rows gets no chip to reveal them. It still helps
    // pick the team, below.
    if (address.clubId) clubId = patch.clubId = address.clubId;

    const team = resolveTeam({ address, clubId, ageGroupId, teams });
    if (team) {
      if (!clubId) patch.clubId = team.club_id;
      patch.teamId = String(team.id);
    }
  }

  if (saved) {
    const named = namedFilters(address);

    const savedAgeGroupId = named.ageGroupId
      ? null
      : knownId(saved.ageGroupId, ageGroups);
    if (savedAgeGroupId !== null) {
      patch.ageGroupId = savedAgeGroupId;
      patch.ageGroupTouched = true;
    }

    const savedSeasonId = named.seasonId
      ? null
      : knownId(saved.seasonId, seasons);
    if (savedSeasonId !== null) patch.seasonId = savedSeasonId;

    if (
      !named.viewTab &&
      (saved.viewTab === 'myclub' || saved.viewTab === 'all')
    ) {
      patch.viewTab = saved.viewTab;
    }

    const savedClubId = knownId(saved.clubId, clubs);
    if (savedClubId !== null) patch.clubId = savedClubId;

    const savedTeamId = knownId(saved.teamId, teams);
    if (savedTeamId !== null) patch.teamId = String(savedTeamId);
  }

  return patch;
};

/**
 * Once the matches are in: the division chips and the competition, which can
 * only be checked against the rows on screen.
 *
 * A division from a season the viewer no longer has is simply not there —
 * drop it and keep the rest; all of them gone lands on [], which is every
 * division. A competition with no chip has no matches here, and selecting it
 * would filter the list to nothing with no chip lit to explain why.
 */
export const rowFilters = ({
  address,
  saved,
  matchTypeId,
  visibleDivisions,
  chipValues,
}) => {
  const patch = {};
  const named = namedFilters(address);

  if (named.divisionIds) {
    patch.divisionIds = keepKnownIds(address.divisionIds, visibleDivisions);
  } else if (saved) {
    patch.divisionIds = keepKnownIds(saved.divisionIds, visibleDivisions);
  }

  if (named.matchTypeId) {
    if (!chipValues.includes(matchTypeId)) patch.matchTypeId = null;
  } else if (saved && chipValues.includes(saved.matchTypeId ?? null)) {
    patch.matchTypeId = saved.matchTypeId ?? null;
  }

  return patch;
};
