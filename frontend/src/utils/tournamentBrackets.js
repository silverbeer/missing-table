// Which knockout bracket a large tournament opens on (SB-1986). Pure.
//
// `brackets` are the /brackets entries: { age_group_id, group, team_ids, … }.

/**
 * The age group to open: the viewer's team's bracket age, else the list
 * view's age when it has a bracket, else the first age with one. Null when
 * there are no brackets.
 */
export function pickBracketAge(brackets, orderedAgeIds, initialAgeId, teamId) {
  if (!brackets?.length) return null;
  if (teamId != null) {
    const mine = orderedAgeIds.find(age =>
      brackets.some(b => b.age_group_id === age && b.team_ids?.includes(teamId))
    );
    if (mine != null) return mine;
  }
  if (
    initialAgeId != null &&
    brackets.some(b => b.age_group_id === initialAgeId)
  ) {
    return initialAgeId;
  }
  return (
    orderedAgeIds.find(age => brackets.some(b => b.age_group_id === age)) ??
    brackets[0].age_group_id
  );
}

/** Of one age's brackets, the viewer's team's, else the first. */
export function pickBracket(ageBrackets, teamId) {
  if (!ageBrackets?.length) return null;
  if (teamId != null) {
    const mine = ageBrackets.find(b => b.team_ids?.includes(teamId));
    if (mine) return mine;
  }
  return ageBrackets[0];
}
