/**
 * A club's teams as league > division > age groups, each sorted: the lines of
 * "IFA Teams" on a fan's profile (SB-1675). `teams` is /api/clubs/:id/teams.
 */
export function groupClubTeams(teams) {
  const leagues = {};

  teams.forEach(team => {
    const leagueId = team.leagues?.id || team.league_id;
    const leagueName =
      team.leagues?.name || team.league_name || 'Unknown League';

    if (!leagues[leagueId]) {
      leagues[leagueId] = {
        id: leagueId,
        name: leagueName,
        divisions: {},
      };
    }

    // Process team_mappings for division and age group info
    const mappings = team.team_mappings || [];
    mappings.forEach(mapping => {
      const divisionId = mapping.divisions?.id || mapping.division_id;
      const divisionName = mapping.divisions?.name || 'Unknown Division';
      const ageGroupId = mapping.age_groups?.id || mapping.age_group_id;
      const ageGroupName = mapping.age_groups?.name || 'Unknown';

      if (!divisionId) return;

      if (!leagues[leagueId].divisions[divisionId]) {
        leagues[leagueId].divisions[divisionId] = {
          id: divisionId,
          name: divisionName,
          ageGroups: {},
        };
      }

      if (
        ageGroupId &&
        !leagues[leagueId].divisions[divisionId].ageGroups[ageGroupId]
      ) {
        leagues[leagueId].divisions[divisionId].ageGroups[ageGroupId] = {
          id: ageGroupId,
          name: ageGroupName,
          leagueId: leagueId,
          divisionId: divisionId,
        };
      }
    });
  });

  // Convert to sorted array
  return Object.values(leagues)
    .map(league => ({
      ...league,
      divisions: Object.values(league.divisions)
        .map(division => ({
          ...division,
          ageGroups: Object.values(division.ageGroups).sort((a, b) =>
            a.name.localeCompare(b.name, undefined, { numeric: true })
          ),
        }))
        .sort((a, b) => a.name.localeCompare(b.name)),
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
}
