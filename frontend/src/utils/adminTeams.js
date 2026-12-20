/** Teams whose name, or whose club's name, has the words. */
export const findTeams = (teams, search) => {
  const q = search.trim().toLowerCase();
  if (!q) return teams;
  return teams.filter(team =>
    [team.name, team.parent_club?.name].some(name =>
      (name || '').toLowerCase().includes(q)
    )
  );
};

export const TEAM_TYPES = [
  { id: 'league', label: 'League Team' },
  { id: 'guest', label: 'Guest Team' },
  { id: 'tournament', label: 'Tournament Team' },
];

const PLAYS = {
  league: ['League', 'Friendly', 'Tournament', 'Playoff'],
  guest: ['Friendly'],
  tournament: ['Tournament', 'Friendly'],
};

/** The match types a new team of this kind starts with, as ids. */
export const matchTypeIdsFor = (teamType, matchTypes) =>
  (PLAYS[teamType] || [])
    .map(name => matchTypes?.find(type => type.name === name)?.id)
    .filter(Boolean);

/** What is missing from a new team, or null when it can be created. */
export const teamProblem = form => {
  if (!form.ageGroupIds.length) return 'Please select at least one age group';
  if (form.teamType === 'league' && !form.divisionId)
    return 'Please select a league and division';
  return null;
};

export const newTeam = form => ({
  name: form.name,
  city: form.city,
  club_id: form.clubId,
  age_group_ids: form.ageGroupIds,
  match_type_ids: form.matchTypeIds,
  division_id: form.divisionId || null,
  academy_team: form.academyTeam,
});

/**
 * Which match types a team plays, per age group, as a Set of
 * `matchType:ageGroup`. One cell is one row on the server.
 */
export const cell = (matchTypeId, ageGroupId) => `${matchTypeId}:${ageGroupId}`;
export const cellIds = key => key.split(':').map(Number);
export const participationOf = rows =>
  new Set((rows || []).map(r => cell(r.match_type_id, r.age_group_id)));

export const participationChanges = (before, after) => ({
  added: [...after].filter(key => !before.has(key)),
  removed: [...before].filter(key => !after.has(key)),
});
