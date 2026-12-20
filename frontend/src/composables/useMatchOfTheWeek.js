import { computed, ref } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { openMatch } from '@/router';

/**
 * Match of the Week for the week and filters on screen (SB-1010, SB-1639): one
 * pick per week, pool and age group. Takes the filters as refs and `weekStart`,
 * a function giving the Monday the API keys a pick on.
 */
export function useMatchOfTheWeek({
  authStore,
  router,
  ageGroups,
  selectedAgeGroupId,
  selectedDivisionIds,
  visibleDivisions,
  weekStart,
}) {
  // Null means nobody picked one, which is the ordinary state and renders as
  // nothing for visitors. `motwLoading` keeps the admin nudge from flashing up
  // during the fetch.
  const motw = ref(null);
  const motwLoading = ref(false);
  const motwSaving = ref(false);

  // The slot on screen (SB-1639): one pick per week, pool and age group. The
  // pool is the Pro Player Pathway only when every selected conference is
  // a Pathway one; any other selection, including none, is the main pool.
  const isPathwayDivisionName = name => /pro player pathway/i.test(name || '');
  const motwPool = computed(() => {
    const selected = selectedDivisionIds.value;
    if (selected.length === 0) return 'main';
    const names = new Map(visibleDivisions.value.map(d => [d.id, d.name]));
    return selected.every(id => isPathwayDivisionName(names.get(id)))
      ? 'pathway'
      : 'main';
  });
  const motwSlotKey = computed(
    () => `${selectedAgeGroupId.value ?? ''}:${motwPool.value}`
  );

  // "U16" or "U16 Pro Player Pathway", for copy that names the slot.
  const motwSlotLabel = computed(() => {
    const ageGroup = ageGroups.value.find(
      ag => ag.id === selectedAgeGroupId.value
    );
    return [
      ageGroup?.name,
      motwPool.value === 'pathway' ? 'Pro Player Pathway' : null,
    ]
      .filter(Boolean)
      .join(' ');
  });

  // The age groups that have a slot in each pool (backend POOLS, SB-1635).
  // Any other age (e.g. U14) has no Match of the Week, so no admin nudge.
  const MOTW_SLOT_AGES = {
    main: ['U15', 'U16', 'U17', 'U19'],
    pathway: ['U16', 'U17', 'U19'],
  };
  const motwSlotExists = computed(() => {
    if (selectedAgeGroupId.value == null) return true;
    const ageGroup = ageGroups.value.find(
      ag => ag.id === selectedAgeGroupId.value
    );
    return (MOTW_SLOT_AGES[motwPool.value] || []).includes(ageGroup?.name);
  });

  // Every slot's pick for the week on screen. The row badge and the detail
  // view read this rather than `motw`: a row is the pick of its own slot
  // whether or not that slot is the one the hero is showing.
  const motwPicks = ref([]);
  const sameMotwSlot = (a, b) =>
    a.pool === b.pool && a.age_group_id === b.age_group_id;
  const inViewedMotwSlot = pick =>
    pick.pool === motwPool.value &&
    (selectedAgeGroupId.value == null ||
      pick.age_group_id === selectedAgeGroupId.value);

  // Responses can land out of order when the age group and the conference
  // change together; only the latest request is allowed to write.
  let motwRequest = 0;
  const fetchMotw = async () => {
    const request = ++motwRequest;
    motwLoading.value = true;
    try {
      // With no age group and no Pathway filter, name no slot at all: the
      // API then answers with the week's first pick, as before SB-1639.
      const params = new URLSearchParams({
        week_start: weekStart(),
      });
      if (selectedAgeGroupId.value != null) {
        params.set('age_group_id', selectedAgeGroupId.value);
      }
      if (selectedAgeGroupId.value != null || motwPool.value === 'pathway') {
        params.set('pool', motwPool.value);
      }
      const data = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/motw?${params}`
      );
      if (request !== motwRequest) return;
      motw.value = data?.motw || null;
      motwPicks.value = data?.picks ?? (data?.motw ? [data.motw] : []);
    } catch (err) {
      if (request !== motwRequest) return;
      // A missing hero is a far smaller failure than a broken Matches tab,
      // so this never surfaces an error state — it just stays unpicked.
      console.error('Error fetching match of the week:', err);
      motw.value = null;
      motwPicks.value = [];
    } finally {
      if (request === motwRequest) motwLoading.value = false;
    }
  };

  // A pick the admin just wrote replaces whatever held its slot. One that
  // landed in another week (the match's own date decides) is not this
  // week's to show.
  const storeMotwPick = pick => {
    if (pick.week_start && pick.week_start !== weekStart()) return;
    motwPicks.value = [
      ...motwPicks.value.filter(p => !sameMotwSlot(p, pick)),
      pick,
    ];
    if (
      (motw.value && sameMotwSlot(motw.value, pick)) ||
      inViewedMotwSlot(pick)
    ) {
      motw.value = pick;
    }
  };

  const motwPickFor = id =>
    motwPicks.value.find(p => p.match && p.match.id === id) || null;

  const isMotw = match => !!motwPickFor(match.id);

  // Pick, or unpick if it is already the pick. One button, because the
  // second click a person wants after picking the wrong match is undo.
  const toggleMotw = async match => {
    try {
      const current = motwPickFor(match.id);
      if (current) {
        // Name the slot: a DELETE without one empties the whole week.
        const params = new URLSearchParams({ pool: current.pool || 'main' });
        if (current.age_group_id != null) {
          params.set('age_group_id', current.age_group_id);
        }
        const weekStart = current.week_start || weekStart();
        await authStore.apiRequest(
          `${getApiBaseUrl()}/api/admin/motw/${weekStart}?${params}`,
          { method: 'DELETE' }
        );
        motwPicks.value = motwPicks.value.filter(p => p !== current);
        if (motw.value && motw.value.match?.id === match.id) {
          motw.value = null;
        }
        return;
      }
      const result = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/admin/motw`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ match_id: match.id }),
        }
      );
      if (result) storeMotwPick(result);
    } catch (err) {
      console.error('Error setting match of the week:', err);
      // Re-read rather than trusting the optimistic value: the pick may have
      // landed in a different week than the one on screen.
      fetchMotw();
    }
  };

  // The editorial line. Written from the strip rather than a settings
  // screen, because the moment you want to write it is the moment you are
  // looking at the pick. Saving re-upserts the same match with the new
  // line, which is what the POST does anyway.
  const saveMotwBlurb = async text => {
    if (!motw.value) return;
    motwSaving.value = true;
    try {
      const result = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/admin/motw`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            match_id: motw.value.match.id,
            blurb: text,
          }),
        }
      );
      motw.value = result || motw.value;
      if (result) storeMotwPick(result);
    } catch (err) {
      // Leave the editor open with the text still in it rather than
      // silently dropping what someone just wrote.
      console.error('Error saving match of the week blurb:', err);
    } finally {
      motwSaving.value = false;
    }
  };

  // SB-1577. The POST replaces the whole pick, so the current blurb rides
  // along — leaving it out would clear it.
  const saveMotwReasons = async reasons => {
    if (!motw.value) return;
    motwSaving.value = true;
    try {
      const result = await authStore.apiRequest(
        `${getApiBaseUrl()}/api/admin/motw`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            match_id: motw.value.match.id,
            blurb: motw.value.blurb ?? null,
            reasons,
          }),
        }
      );
      motw.value = result || motw.value;
      if (result) storeMotwPick(result);
    } catch (err) {
      console.error('Error saving match of the week reasons:', err);
    } finally {
      motwSaving.value = false;
    }
  };

  const shareMotw = match =>
    openMatch(router, match.id, {
      share: true,
      motw: motwPickFor(match.id),
    });

  return {
    motw,
    motwPicks,
    motwPool,
    motwSlotKey,
    motwSlotLabel,
    motwSlotExists,
    motwLoading,
    motwSaving,
    motwPickFor,
    isMotw,
    fetchMotw,
    toggleMotw,
    saveMotwBlurb,
    saveMotwReasons,
    shareMotw,
  };
}
