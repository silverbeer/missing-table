/**
 * Tournament Match of the Day — which picks the page shows (SB-1750, SB-1927,
 * SB-1929).
 *
 * A pick is one per (tournament, day, age group, stage), so a multi-age
 * tournament can hold several for the same day, and so can one age group at
 * a Fest day that plays several competitions (Showcase, AD Cup, GA Cup
 * Qualifier). The banner follows what is being viewed: the day (the day
 * chip, else today), the age group, and the Stage chip when one is
 * selected — never another day's, another age group's or another stage's
 * pick.
 */

/**
 * A pick's age group id. Picks from before the SB-1750 migration may lack
 * `age_group_id`; their match still says which age group it is.
 */
export function pickAgeGroupId(pick) {
  return (
    pick?.age_group_id ??
    pick?.match?.age_group_id ??
    pick?.match?.age_group?.id ??
    null
  );
}

/**
 * A pick's stage key: '' for a match with no round (a tournament without
 * stages). Picks from before SB-1927 carry their match's stage.
 */
export function pickStage(pick) {
  return pick?.stage ?? pick?.match?.stage_key ?? '';
}

/**
 * The picks to show as banners, in the order the API returned them (by age
 * group, then stage, within a day).
 *
 * - `day`: the date key being viewed — the selected day chip, or the
 *   viewer's local today (`localDateKey()`) when there is none; only that
 *   day's picks are shown.
 * - `ageGroupId`: the age group on screen. `null` is "All Ages": every pick
 *   for the day.
 * - `stage`: the Stage chip on screen. `null` is every stage: one banner per
 *   stage that has a pick.
 *
 * No pick for what is viewed is `[]`: absent renders as absent.
 */
export function picksForView(
  picks,
  { day, ageGroupId = null, stage = null } = {}
) {
  if (!Array.isArray(picks) || !day) return [];
  return picks.filter(
    p =>
      p &&
      String(p.match_date).slice(0, 10) === day &&
      (ageGroupId == null || pickAgeGroupId(p) === ageGroupId) &&
      (stage == null || pickStage(p) === stage)
  );
}
