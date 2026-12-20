/**
 * Both teams as the live scorer needs them (SB-2256): squad, lineup, and who is
 * on the pitch right now. `props` are LiveAdminControls' own: the match, its
 * events, the saved lineups and the functions that fetch them.
 */
import { computed, ref } from 'vue';
import { getFormations } from '@/config/formations';
import {
  changesOf,
  pitchTimeline,
  replay,
  sentOff,
  startingPitch,
  toPitchEvent,
} from '@/utils/onPitch';
import { withoutSentOff } from '@/utils/sendingOff';

export function useLiveSquads(props) {
  const rosters = ref({ home: [], away: [] });
  const rostersLoading = ref(false);
  const loading = ref(false);
  const loadError = ref(null);
  let loaded = false;
  let rostersAsked = null;
  let lineupsAsked = null;

  // Asked for once, however many dialogs want it; again after a failure.
  const loadRosters = () => {
    if (!props.fetchRosters) return Promise.resolve();
    if (!rostersAsked) {
      rostersLoading.value = true;
      rostersAsked = props
        .fetchRosters()
        .then(found => {
          rosters.value = { home: found.home || [], away: found.away || [] };
        })
        .catch(err => {
          rostersAsked = null;
          throw err;
        })
        .finally(() => {
          rostersLoading.value = false;
        });
    }
    return rostersAsked;
  };

  const loadLineups = () => {
    if (!props.fetchLineups) return Promise.resolve();
    lineupsAsked ??= props.fetchLineups().catch(err => {
      lineupsAsked = null;
      throw err;
    });
    return lineupsAsked;
  };

  /** For a screen that is no use without them: says when it fails (SB-118). */
  const load = async () => {
    // A team with no lineup may have been given one by somebody else since.
    if (loaded && teams.value.every(t => t.lineup)) return;
    loading.value = !loaded;
    loadError.value = null;
    // What the goal dialog read may be old by now.
    lineupsAsked = null;
    try {
      await Promise.all([loadRosters(), loadLineups()]);
      loaded = true;
    } catch (err) {
      console.error('Failed to load lineups and rosters:', err);
      if (!loaded) {
        loadError.value =
          'Could not load lineups. Check your connection and retry.';
      }
    } finally {
      loading.value = false;
    }
  };

  /** For a dialog that still works without: a name can be typed. */
  const loadQuietly = () => {
    const failed = err => console.error('Failed to load squads:', err);
    loadRosters().catch(failed);
    loadLineups().catch(failed);
  };

  // Who is on the pitch now: the kick-off XI with the match's subs, moves and
  // sendings-off replayed oldest first, as the Android scorer does (SB-2119).
  const side = (id, name, roster, lineup) => {
    const order =
      getFormations(props.sportType)[lineup?.formation_name]?.positions || [];
    const changes = changesOf(
      pitchTimeline(props.pitchEvents, props.events, id).map(toPitchEvent)
    );
    const start = startingPitch(lineup, order);
    const now = start ? replay(start, changes) : null;
    return {
      id,
      name,
      roster,
      lineup,
      // Who can still score, assist or be booked (SB-2118).
      squad: withoutSentOff(roster, props.events),
      order: order.map(p => p.position),
      // null with no lineup saved.
      pitch: now ? now.slots : null,
      vacated: now ? now.vacated : {},
      sentOff: sentOff(changes),
    };
  };

  const teams = computed(() => {
    const match = props.matchState;
    return [
      side(
        match.home_team_id,
        match.home_team_name,
        rosters.value.home,
        props.homeLineup
      ),
      side(
        match.away_team_id,
        match.away_team_name,
        rosters.value.away,
        props.awayLineup
      ),
    ];
  });

  return {
    teams,
    rostersLoading,
    loading,
    loadError,
    load,
    loadQuietly,
  };
}
