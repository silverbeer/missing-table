import { ref, unref } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { canEditMatch } from '@/utils/matchPermissions';

/**
 * What to send for a score typed into a match row. It is a result, not a plan,
 * so a scheduled match becomes completed; anything already beyond that (live,
 * forfeit) keeps the status it has.
 */
export function scorePatch(match, entered) {
  const body = {
    home_score: entered.home_score,
    away_score: entered.away_score,
  };
  if (match.match_status === 'scheduled' || match.match_status == null) {
    body.match_status = 'completed';
  }
  if (entered.home_penalty_score != null) {
    body.home_penalty_score = entered.home_penalty_score;
    body.away_penalty_score = entered.away_penalty_score;
  }
  return body;
}

/**
 * A row with a saved score on it. The answer carries the match's own columns,
 * so the row keeps its team, club and age-group objects.
 */
export function withScore(row, updated) {
  return {
    ...row,
    home_score: updated.home_score,
    away_score: updated.away_score,
    home_penalty_score: updated.home_penalty_score,
    away_penalty_score: updated.away_penalty_score,
    match_status: updated.match_status ?? updated.status,
  };
}

/**
 * Scoring from the row itself: scores arrive round by round during a
 * tournament weekend. One row at a time is in flight; the id is what the row
 * watches to know its own write finished.
 *
 * @param {import('vue').Ref<object|null>} tournament - holds `matches`
 */
export function useInlineScoring(tournament) {
  const authStore = useAuthStore();
  const savingMatchId = ref(null);
  const saveErrorMatchId = ref(null);
  const saveError = ref('');

  const canEdit = match =>
    canEditMatch(match, {
      isAdmin: unref(authStore.isAdmin),
      isClubManager: unref(authStore.isClubManager),
      isTeamManager: unref(authStore.isTeamManager),
      clubId: unref(authStore.userClubId) ?? null,
      teamId: unref(authStore.userTeamId) ?? null,
    });

  const applyUpdate = updated => {
    const matches = tournament.value?.matches;
    if (!updated?.id || !matches?.some(m => m.id === updated.id)) return;
    tournament.value = {
      ...tournament.value,
      matches: matches.map(m =>
        m.id === updated.id ? withScore(m, updated) : m
      ),
    };
  };

  const save = async entered => {
    const match = entered?.match;
    if (!match) return;
    savingMatchId.value = match.id;
    saveErrorMatchId.value = null;
    saveError.value = '';
    const body = scorePatch(match, entered);
    try {
      const updated = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/matches/${match.id}`,
        { method: 'PATCH', body: JSON.stringify(body) }
      );
      applyUpdate(updated ?? { id: match.id, ...body });
    } catch (err) {
      saveErrorMatchId.value = match.id;
      saveError.value = err?.message || 'Could not save the score.';
    } finally {
      savingMatchId.value = null;
    }
  };

  /** The props a match row needs to be scored in place. */
  const rowProps = match => ({
    canEdit: canEdit(match),
    saving: savingMatchId.value === match.id,
    saveError: saveErrorMatchId.value === match.id ? saveError.value : '',
  });

  return { applyUpdate, save, rowProps };
}
