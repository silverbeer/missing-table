/**
 * The cards about one team rather than one match: the Fest Team Schedule
 * (SB-1917) and the Team's Path (SB-1918). Loads the chosen team's card when
 * such a template is picked, and keeps each until `reset`.
 */
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { teamPath } from '@/utils/teamPath';
import {
  groupFinish,
  opponentInitials,
  rowDensity,
  scheduleEyebrow,
  schedulePhase,
  scheduleRecord,
  scheduleRows,
  teamGroup,
  topScorers,
} from '@/utils/festSchedule';

/**
 * - `match`, `open`: refs
 * - `kind`: a ref to 'schedule', 'path', or null for a card about the match
 */
export function useTeamCard({ match, open, kind }) {
  const authStore = useAuthStore();
  const side = ref('home');
  const cards = ref({});
  const error = ref(null);
  const options = computed(() => [
    { value: 'home', label: match.value?.home_team_name || 'Home' },
    { value: 'away', label: match.value?.away_team_name || 'Away' },
  ]);
  const teamId = computed(() =>
    side.value === 'away'
      ? match.value?.away_team_id
      : match.value?.home_team_id
  );
  const card = computed(() =>
    kind.value ? cards.value[`${kind.value}:${teamId.value}`] || null : null
  );
  const schedule = computed(() =>
    kind.value === 'schedule' ? card.value : null
  );
  const path = computed(() => (kind.value === 'path' ? card.value : null));
  const api = path => authStore.apiRequest(`${getApiBaseUrl()}${path}`);

  // The recap's extras. Either may come back empty; the card then leaves
  // that line out rather than showing a zero.
  const loadGroupFinish = async (matches, teamId) => {
    const group = teamGroup(matches, teamId);
    if (!group) return { group: null, finish: null };
    const q = new URLSearchParams({
      group,
      age_group_id: String(match.value.age_group_id),
      limit: '200',
    });
    try {
      const data = await api(
        `/api/tournaments/${match.value.tournament_id}/matches?${q}`
      );
      return { group, finish: groupFinish(data?.matches, teamId) };
    } catch {
      return { group, finish: null };
    }
  };
  const loadScorers = async (rows, teamId) => {
    const finals = rows.filter(r => r.status === 'final');
    const lists = await Promise.all(
      finals.map(r => api(`/api/matches/${r.id}/live/events`).catch(() => []))
    );
    return topScorers(lists.flat(), teamId);
  };

  const load = async () => {
    const m = match.value;
    const team = teamId.value;
    const wanted = kind.value;
    const key = `${wanted}:${team}`;
    if (!wanted || !m?.tournament_id || !team || cards.value[key]) return;
    error.value = null;
    const away = side.value === 'away';
    const teamName = away ? m.away_team_name : m.home_team_name;
    const club = away ? m.away_team_club : m.home_team_club;
    const age = m.age_group_name;
    const teamMeta = {
      teamName,
      teamLogoUrl: club?.logo_url || null,
      teamInitials: opponentInitials(teamName),
      ageGroup: age && age !== 'Unknown' ? age : null,
    };
    const store = card => {
      cards.value = { ...cards.value, [key]: card };
    };
    try {
      const q = new URLSearchParams({ team_id: String(team), limit: '50' });
      if (m.age_group_id) q.set('age_group_id', String(m.age_group_id));
      const data = await api(
        `/api/tournaments/${m.tournament_id}/matches?${q}`
      );
      const matches = data?.matches || [];
      if (wanted === 'path') {
        if (!matches.length) {
          error.value = 'No matches found for this team in this tournament.';
          return;
        }
        store({
          ...teamMeta,
          tournamentName: m.tournament_name || null,
          ...teamPath(matches, team, m.tournament_location),
        });
        return;
      }
      const rows = scheduleRows(matches, team, m.tournament_location);
      if (!rows.length) {
        error.value = 'No Fest matches found for this team.';
        return;
      }
      const phase = schedulePhase(rows);
      const extras =
        phase === 'recap'
          ? {
              ...(await loadGroupFinish(matches, team)),
              scorers: await loadScorers(rows, team),
            }
          : { group: null, finish: null, scorers: null };
      store({
        ...teamMeta,
        phase,
        eyebrow: scheduleEyebrow(phase, rows),
        rows,
        record: scheduleRecord(rows),
        density: rowDensity(rows.length),
        ...extras,
      });
    } catch {
      error.value = "Couldn't load this team's matches. Try again.";
    }
  };

  watch([open, teamId, kind], () => {
    if (open.value && kind.value) load();
  });

  const reset = startSide => {
    side.value = startSide;
    cards.value = {};
    error.value = null;
  };

  return { side, options, teamId, card, schedule, path, error, reset };
}
