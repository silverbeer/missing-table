import { teamDivisionFor } from '@/utils/teamDivisions';

/**
 * The Matches page's club and team pickers (SB-2270). Plain functions: the
 * page passes the age group and league it is showing.
 */

/**
 * Clubs sharing a league with this club: a club fan's picker offers the clubs
 * their own club plays, not every club. A club with no league known offers
 * every club.
 */
export const clubsSharingLeagues = (clubs, teams, clubId) => {
  const userLeagueIds = new Set(
    teams.filter(t => t.club_id === clubId && t.league_id).map(t => t.league_id)
  );
  if (userLeagueIds.size === 0) return clubs;
  const sharedClubIds = new Set(
    teams
      .filter(t => t.league_id && userLeagueIds.has(t.league_id))
      .map(t => t.club_id)
  );
  return clubs.filter(c => sharedClubIds.has(c.id));
};

/** Only the age groups some team plays. */
export const ageGroupsWithTeams = (ageGroups, teams) => {
  const ids = new Set();
  for (const team of teams) {
    for (const ag of team.age_groups || []) ids.add(ag.id);
  }
  return ageGroups.filter(ag => ids.has(ag.id));
};

/** "IFA (Homegrown - Northeast)": a team with its division and conference. */
export const teamLabelFor = (team, ageGroupId, leagueId) => {
  const division = teamDivisionFor(team, ageGroupId, { leagueId });
  if (division) {
    return `${team.name} (${division.league_name || 'Unknown'} - ${division.name})`;
  }
  return team.name;
};

/** By division name, then team name; a team with no division last. */
export const sortTeamsByLeague = (teams, ageGroupId, leagueId) =>
  [...teams].sort((a, b) => {
    const opts = { leagueId };
    const leagueA = teamDivisionFor(a, ageGroupId, opts)?.league_name || 'ZZZ';
    const leagueB = teamDivisionFor(b, ageGroupId, opts)?.league_name || 'ZZZ';
    return leagueA.localeCompare(leagueB) || a.name.localeCompare(b.name);
  });

/** What the My Club heading says about a team, or null when unknown. */
export const teamLeagueInfo = (team, ageGroupId, leagueId) => {
  if (!team) return null;
  const ageGroup = team.age_groups.find(ag => ag.id === ageGroupId);
  const division = teamDivisionFor(team, ageGroupId, { leagueId });
  if (!ageGroup || !division) return null;
  return {
    ageGroup: ageGroup.name,
    division: division.name,
    league: division.league_name || 'Unknown League',
    sportType: division.sport_type || 'soccer',
  };
};
