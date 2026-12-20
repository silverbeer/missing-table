import { computed, ref } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useTeamFollows } from '@/composables/useTeamFollows';
import { useAuthStore } from '@/stores/auth';
import { hasAnyRole } from '@/utils/roles';

/**
 * The squads a fan gets match alerts for (SB-1543, SB-1608, SB-1618): what they
 * follow, as chips, and the picker for their own club.
 */
export function useMatchAlerts() {
  const authStore = useAuthStore();
  // null until loaded; stays null for non-fans so the card does not render.
  const teamOptions = ref(null);
  const showSquadPicker = ref(false);
  const squadSaving = ref(false);
  const squadSaveError = ref(null);
  const selectedSquads = ref(new Set());
  const { follows, refresh: refreshFollows, unfollow } = useTeamFollows();

  const pickOptions = computed(() => teamOptions.value?.options || []);

  const squadKey = (teamId, ageGroupId) => `${teamId}:${ageGroupId}`;

  const sameSlot = (a, b) =>
    a.league_name === b.league_name && a.age_group?.id === b.age_group?.id;

  // "IFA · Homegrown · U15"; the team name is added only when the club has
  // more than one squad at that league and age (the futsal case).
  const optionLabel = option => {
    const parts = [
      option.club_name || teamOptions.value?.club?.name,
      option.league_name,
      option.age_group?.name,
    ];
    if (pickOptions.value.filter(o => sameSlot(o, option)).length > 1) {
      parts.push(option.name);
    }
    return parts.filter(Boolean).join(' · ');
  };

  // Inside a league group the league is already the heading.
  const squadOptionLabel = option => {
    const crowded =
      pickOptions.value.filter(o => sameSlot(o, option)).length > 1;
    return crowded
      ? `${option.age_group?.name} · ${option.name}`
      : option.age_group?.name;
  };

  // The team a manager or admin assigned by invite; never the fan's choice.
  const currentOption = computed(() => {
    const opts = teamOptions.value;
    if (!opts?.current_team_id || !opts?.current_age_group_id) return null;
    return (
      pickOptions.value.find(
        o =>
          o.team_id === opts.current_team_id &&
          o.age_group?.id === opts.current_age_group_id
      ) || null
    );
  });

  // A follow from before squads existed (no age group) covers every age
  // group of its team, so it shows as all of that team's squads.
  const followedSquadKeys = computed(() => {
    const keys = new Set();
    for (const f of follows.value) {
      if (f.age_group_id != null) {
        keys.add(squadKey(f.team_id, f.age_group_id));
      } else {
        pickOptions.value
          .filter(o => o.team_id === f.team_id)
          .forEach(o => keys.add(squadKey(o.team_id, o.age_group.id)));
      }
    }
    return keys;
  });

  const clubTeamIds = computed(
    () => new Set(pickOptions.value.map(o => o.team_id))
  );

  // One chip per follow row: a whole-team follow is one "every age group"
  // chip, not one per squad (SB-1618).
  const chipFor = f => {
    const age = f.age_group_id ?? null;
    const key = `${f.team_id}-${age ?? 'all'}`;
    const option = pickOptions.value.find(
      o => o.team_id === f.team_id && (age == null || o.age_group?.id === age)
    );
    let label;
    if (option && age != null) {
      label = optionLabel(option);
    } else if (option) {
      label = [
        option.club_name || teamOptions.value?.club?.name,
        option.league_name,
        'every age group',
      ]
        .filter(Boolean)
        .join(' · ');
    } else {
      label = [
        f.team?.name || `Team #${f.team_id}`,
        f.team?.division?.leagues?.name,
        f.age_group?.name || 'every age group',
      ]
        .filter(Boolean)
        .join(' · ');
    }
    return { key, label, teamId: f.team_id, ageGroupId: age };
  };

  const clubAlerts = computed(() =>
    follows.value.filter(f => clubTeamIds.value.has(f.team_id)).map(chipFor)
  );

  const otherAlerts = computed(() =>
    follows.value.filter(f => !clubTeamIds.value.has(f.team_id)).map(chipFor)
  );

  const stopAlerts = async chip => {
    squadSaveError.value = null;
    const result = await unfollow(chip.teamId, chip.ageGroupId);
    if (result?.success === false) {
      squadSaveError.value = 'Could not stop those alerts';
    }
  };

  const squadGroups = computed(() => {
    const groups = new Map();
    pickOptions.value
      .filter(o => o.age_group)
      .forEach(o => {
        const league = o.league_name || 'Other';
        if (!groups.has(league)) groups.set(league, []);
        groups.get(league).push(o);
      });
    return [...groups].map(([league, options]) => ({ league, options }));
  });

  const fetchTeamOptions = async () => {
    if (!hasAnyRole(['team-fan', 'club-fan'], authStore.state.profile?.role)) {
      return;
    }
    try {
      teamOptions.value = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/me/team-options`
      );
    } catch (error) {
      // A 403 means this account does not pick a team; leave the card out.
      console.error('Error fetching team options:', error);
      teamOptions.value = null;
    }
  };

  const openSquadPicker = () => {
    selectedSquads.value = new Set(followedSquadKeys.value);
    squadSaveError.value = null;
    showSquadPicker.value = true;
  };

  const closeSquadPicker = () => {
    showSquadPicker.value = false;
    squadSaveError.value = null;
  };

  const toggleSquad = option => {
    const key = squadKey(option.team_id, option.age_group.id);
    const next = new Set(selectedSquads.value);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    selectedSquads.value = next;
  };

  const saveSquads = async () => {
    if (squadSaving.value) return;
    squadSaving.value = true;
    squadSaveError.value = null;
    const squads = pickOptions.value
      .filter(o =>
        selectedSquads.value.has(squadKey(o.team_id, o.age_group?.id))
      )
      .map(o => ({ team_id: o.team_id, age_group_id: o.age_group.id }));
    try {
      await authStore.apiRequest(`${getApiBaseUrl()}/api/me/squad-follows`, {
        method: 'PUT',
        body: JSON.stringify({ squads }),
      });
      await refreshFollows();
      showSquadPicker.value = false;
    } catch (error) {
      // The API's detail ("Pick only squads in your club") is the sentence
      // the fan needs.
      squadSaveError.value = error.message || 'Could not save your squads';
    } finally {
      squadSaving.value = false;
    }
  };

  return {
    teamOptions,
    showSquadPicker,
    squadSaving,
    squadSaveError,
    selectedSquads,
    currentOption,
    clubAlerts,
    otherAlerts,
    stopAlerts,
    squadGroups,
    squadKey,
    optionLabel,
    squadOptionLabel,
    fetchTeamOptions,
    openSquadPicker,
    closeSquadPicker,
    toggleSquad,
    saveSquads,
  };
}
