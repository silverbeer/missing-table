import { computed, onUnmounted, ref, watch } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { formatDayBand } from '@/utils/tournamentSections';
import { localDateKey, relativeDayLabel } from '@/utils/tournamentStatus';
import {
  pickAgeGroupId,
  picksForView,
  pickStage,
} from '@/utils/tournamentMotd';

/**
 * Tournament Match of the Day (SB-1560). Picks are decoration on top of the
 * schedule: a failed fetch leaves the page as it would be with no picks.
 *
 * @param {object} view - refs of what is on screen: `selectedId`,
 *   `selectedMatches`, `day` (the open day chip, or null), `ageGroupId`, and
 *   `stage` (null = all; 'none' = matches with no round).
 */
export function useTournamentMotd({
  selectedId,
  selectedMatches,
  day: viewedDay,
  ageGroupId,
  stage,
}) {
  const picks = ref([]);
  let gone = false;
  onUnmounted(() => {
    gone = true;
  });

  // The day the banner follows (SB-1929): the open day chip, else the viewer's
  // today (a tournament without days, or one team's every day).
  const day = computed(() => viewedDay.value ?? localDateKey());
  const dayLabel = computed(
    () => relativeDayLabel(day.value) || formatDayBand(day.value)
  );

  // With a day open, only that day's picks are asked for, so the row chips are
  // that day's too. Without one, every pick.
  const load = async id => {
    if (gone) return;
    const asked = viewedDay.value;
    const url = new URL(`${getApiBaseUrl()}/api/tournaments/${id}/motd`);
    if (asked) url.searchParams.set('date', asked);
    try {
      const data = await useAuthStore().apiRequest(url.toString(), {
        method: 'GET',
      });
      // A late answer for a tournament or day the visitor has already left.
      if (gone || selectedId.value !== id || viewedDay.value !== asked) return;
      picks.value = Array.isArray(data?.picks) ? data.picks : [];
    } catch (err) {
      console.error('Error fetching match of the day:', err);
    }
  };
  watch(viewedDay, () => {
    if (selectedId.value != null) load(selectedId.value);
  });

  // The day's picks for the age group on screen (SB-1750) and the Stage chip
  // (SB-1927): never another age group's or stage's. `liveMatch` is the page's
  // own copy, kept current by realtime; the pick's is a snapshot, and all there
  // is when the match is not on the loaded page.
  const banners = computed(() =>
    picksForView(picks.value, {
      day: day.value,
      ageGroupId: ageGroupId.value,
      stage: stage.value === 'none' ? '' : (stage.value ?? null),
    }).map((pick, i) => {
      const id = pick.match?.id;
      return {
        key: `${pickAgeGroupId(pick) ?? 'none'}-${pickStage(pick)}-${id ?? i}`,
        pick,
        liveMatch:
          id == null
            ? null
            : selectedMatches.value.find(m => m.id === id) || null,
      };
    })
  );
  const matchIds = computed(() =>
    picks.value.map(p => p.match?.id).filter(id => id != null)
  );

  return { picks, dayLabel, banners, matchIds, load };
}
