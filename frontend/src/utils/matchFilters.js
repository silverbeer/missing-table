import {
  combinedLabel,
  combinedTitle,
  competitionOfLeague,
  topLevelLeagueName,
} from '@/utils/competitions';
import { liveFirst } from '@/utils/matchRow';

/**
 * The Matches page's competition and conference filters (SB-2270). Plain
 * functions over the matches on screen and the API's lists, so the list, the
 * chip counts and the season summary cannot disagree about what is counted.
 */

/**
 * Which match_type ids count towards qualification — League and Flex today.
 * Read from the API rather than hardcoded so the next qualifying competition
 * needs one flag in one row, not an edit here, in the CLI and in the
 * standings (SB-849).
 */
export const qualifyingTypeIdsOf = matchTypes =>
  (matchTypes || []).filter(t => t.counts_for_qualification).map(t => t.id);

/**
 * 'rating' is what the MT Power Rating reads: the qualifying competitions
 * plus the tournaments flagged counts_for_power_rating (MLS NEXT Fest;
 * SB-2141). The API marks those matches `in_rated_tournament`, so the next
 * rated event needs one flag in one row, not an edit here (SB-2186).
 */
export const countsForRating = (match, qualifyingIds) =>
  qualifyingIds.includes(match.match_type_id) ||
  Boolean(match.in_rated_tournament);

/**
 * Which match_type ids a competition selection covers, or null for all. The
 * selection is an id, 'qualifying', 'rating', or null for every competition.
 */
export const selectedTypeIds = (selection, qualifyingIds) => {
  if (selection === null) return null;
  if (selection === 'qualifying' || selection === 'rating') {
    return qualifyingIds;
  }
  return [selection];
};

/** Whether a match is in the competition selection. */
export const matchInType = (match, selection, qualifyingIds) => {
  if (selection === 'rating') return countsForRating(match, qualifyingIds);
  const ids = selectedTypeIds(selection, qualifyingIds);
  return ids === null || ids.includes(match.match_type_id);
};

/**
 * One chip per competition actually present in `rows`, in display_order,
 * plus the synthetic Qualifying, Power Rating and All.
 *
 * Competitions with no matches get no chip. U13 plays no Flex, and a Flex
 * chip that always returns nothing is the empty state CLAUDE.md warns about —
 * it promises data that is not coming.
 */
export const matchTypeChipsFor = (rows, matchTypes) => {
  const qualifyingIds = qualifyingTypeIdsOf(matchTypes);
  const counts = new Map();
  for (const m of rows) {
    counts.set(m.match_type_id, (counts.get(m.match_type_id) || 0) + 1);
  }

  const present = (matchTypes || [])
    .filter(t => counts.get(t.id))
    .map(t => ({
      key: String(t.id),
      label: t.name,
      value: t.id,
      count: counts.get(t.id),
      qualifies: Boolean(t.counts_for_qualification),
    }));

  const chips = [...present];

  // Qualifying sits immediately after the types it combines, and only
  // when it says something they do not: with a single qualifying
  // competition present it would just restate that chip.
  const qualifying = present.filter(c => c.qualifies);
  if (qualifying.length > 1) {
    const total = qualifying.reduce((sum, c) => sum + c.count, 0);
    const lastIndex = chips.map(c => c.qualifies).lastIndexOf(true);
    const names = qualifying.map(c => c.label);
    chips.splice(lastIndex + 1, 0, {
      key: 'qualifying',
      label: combinedLabel(names),
      title: combinedTitle(names),
      value: 'qualifying',
      count: total,
      qualifies: true,
    });
  }

  // Power Rating: League + Flex + the rated tournaments. Only when a
  // rated tournament match is here beside League or Flex — otherwise it
  // restates the Qualifying (or League, or Tournament) chip.
  const ratedTournament = rows.filter(
    m => m.in_rated_tournament && !qualifyingIds.includes(m.match_type_id)
  ).length;
  if (ratedTournament > 0 && qualifying.length > 0) {
    const lastIndex = chips.map(c => c.qualifies).lastIndexOf(true);
    chips.splice(lastIndex + 1, 0, {
      key: 'rating',
      label: 'Power Rating',
      title:
        'The matches the MT Power Rating counts: League, Flex and rated tournaments such as MLS NEXT Fest',
      value: 'rating',
      count: rows.filter(m => countsForRating(m, qualifyingIds)).length,
      qualifies: false,
    });
  }

  chips.push({
    key: 'all',
    label: 'All',
    value: null,
    count: rows.length,
    qualifies: false,
  });
  return chips;
};

/** The conferences of the matches on screen, by name. */
export const visibleDivisionsOf = matches => {
  if (!matches || !Array.isArray(matches)) return [];
  const seen = new Map();
  for (const match of matches) {
    if (match.division && match.division_id && !seen.has(match.division_id)) {
      seen.set(match.division_id, {
        id: match.division_id,
        name: match.division.name || match.division_name,
        league_id:
          match.division.league_id ?? match.division.leagues?.id ?? null,
      });
    }
  }
  return Array.from(seen.values()).sort((a, b) => a.name.localeCompare(b.name));
};

/**
 * Conferences grouped by the competition their tables belong to — League
 * conferences, then Flex conferences — in match_types.display_order. A league
 * that does not say (an API predating leagues.match_type_id) groups as
 * "Other", and with a single group no label is shown.
 */
export const conferenceGroupsOf = (divisions, leagues, matchTypes) => {
  const order = new Map(
    (matchTypes || []).map((t, i) => [t.name, t.display_order ?? i])
  );
  const groups = new Map();
  for (const conference of divisions) {
    const competition = competitionOfLeague(
      leagues,
      matchTypes,
      conference.league_id
    );
    const key = competition ?? 'other';
    if (!groups.has(key)) {
      groups.set(key, {
        key: key.toLowerCase().replace(/[^a-z0-9]+/g, '-'),
        label: competition ?? 'Other',
        order: competition ? (order.get(competition) ?? 99) : 999,
        conferences: [],
      });
    }
    groups.get(key).conferences.push(conference);
  }
  return Array.from(groups.values()).sort((a, b) => a.order - b.order);
};

/**
 * Every club's matches, by top-level division, live ones first. A Flex
 * fixture's conference belongs to the Flex league, whose parent is Homegrown,
 * so it files there (SB-1040).
 */
export const byTopLeague = (matches, leagues) => {
  const groups = { homegrown: [], academy: [], other: [] };
  for (const match of matches) {
    const name = topLevelLeagueName(leagues, match);
    if (name === 'Homegrown') groups.homegrown.push(match);
    else if (name === 'Academy') groups.academy.push(match);
    else groups.other.push(match);
  }
  for (const list of Object.values(groups)) list.sort(liveFirst);
  return groups;
};
