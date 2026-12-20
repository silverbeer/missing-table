import { computed } from 'vue';
import { clubFromTeam } from '@/utils/clubDay';
import { leagueBadge } from '@/utils/tournamentDays';

// "U9" before "U15": the number, not the string.
const byAgeNumber = (a, b) =>
  (parseInt(String(a.name).replace(/\D/g, ''), 10) || 0) -
  (parseInt(String(b.name).replace(/\D/g, ''), 10) || 0);

/** The first thing `read` finds on this team's side of its matches. */
function fromOwnSide(matches, teamId, read) {
  for (const m of matches) {
    for (const side of ['home', 'away']) {
      if (m[`${side}_team`]?.id !== teamId) continue;
      const found = read(m, side);
      if (found) return found;
    }
  }
  return null;
}

/**
 * The one team a tournament page is showing (SB-1870). A deep-linked team
 * carries only its id, so its side and club are then read from its matches.
 */
export function useSelectedTeam({ team, ageGroupId, ageGroups, matches }) {
  // HG or AD (SB-2054): a club can bring a Homegrown and two Academy teams
  // named alike. '' when unknown.
  const side = computed(() => {
    if (!team.value) return '';
    return (
      leagueBadge(team.value.league) ||
      fromOwnSide(matches.value, team.value.team_id, (m, s) =>
        leagueBadge(m[`${s}_team_league`])
      ) ||
      ''
    );
  });

  /** Youngest first, for the switch (SB-1892). */
  const ages = computed(() =>
    [...(team.value?.age_groups || [])].sort(byAgeNumber)
  );
  const ageName = computed(
    () =>
      [...ageGroups.value, ...ages.value].find(ag => ag.id === ageGroupId.value)
        ?.name ?? ''
  );

  /** "IFA · AD · U15". */
  const label = computed(() =>
    team.value
      ? [team.value.name || 'Selected team', side.value, ageName.value]
          .filter(Boolean)
          .join(' · ')
      : ''
  );

  const club = computed(() => {
    if (!team.value) return null;
    return (
      clubFromTeam(team.value) ||
      fromOwnSide(matches.value, team.value.team_id, (m, s) => {
        const c = m[`${s}_team_club`];
        return c?.id != null
          ? { id: c.id, name: c.name, logo_url: c.logo_url }
          : null;
      })
    );
  });

  return { ages, ageName, label, club };
}
