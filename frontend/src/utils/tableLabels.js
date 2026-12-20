import { combinedLabel, combinedTitle } from '@/utils/competitions';

/**
 * What the Table says about the competitions on it (SB-2269): the chips to
 * pick one, and the notes under them. Plain functions over the API's answers.
 */

/**
 * One chip per competition actually played by this selection that produces
 * a table (match_types.has_standings, SB-1037), in the order the API gives
 * (display_order), plus a synthetic combined chip.
 *
 * Tournament and Friendly are played here too, and the Matches tab shows
 * them; a *table* of them is not a standing. `has_standings` is hidden only
 * when the API says false — an API that predates the column sends nothing,
 * and hiding every competition on that is the worse failure.
 */
export const competitionChipsFor = competitions => {
  const present = (competitions || [])
    .filter(c => c.has_standings !== false)
    .map(c => ({
      key: String(c.id),
      label: c.name,
      value: c.name,
      title: '',
      qualifies: Boolean(c.counts_for_qualification),
    }));

  const chips = [...present];

  // The combined chip only says something the individual chips do not
  // when it combines more than one of them. It is labelled with what it
  // combines — "League + Flex" — read from the API, never from a name
  // list here (SB-849). "Qualifying" read as a round.
  const qualifying = present.filter(c => c.qualifies);
  if (qualifying.length > 1) {
    const names = qualifying.map(c => c.label);
    const lastIndex = chips.map(c => c.qualifies).lastIndexOf(true);
    chips.splice(lastIndex + 1, 0, {
      key: 'qualifying',
      label: combinedLabel(names),
      value: 'qualifying',
      title: combinedTitle(names),
      qualifies: true,
    });
  }

  return chips;
};

/**
 * The competition a division opens on: the one its own conferences are the
 * tables of — League for Homegrown and Academy. `in_division` counts matches
 * filed to the division's own conferences rather than a child league's,
 * which is how the API says so without a league-name lookup.
 */
export const defaultMatchTypeFor = competitions => {
  const own = (competitions || []).find(c => c.in_division > 0);
  return own?.name || competitions?.[0]?.name || 'League';
};

/**
 * Flex has no draws: a match level after regulation goes to penalties, and
 * the shootout is worth points (SB-1027). `names` are the competitions on
 * the table that do that, from the API.
 */
export const shootoutText = names => {
  const joined = (names || []).join(' + ');
  if (!joined) return '';
  return (
    `${joined}: a match level after regulation goes to penalties. ` +
    'Shootout winner 2 pts, loser 1. Counted as a draw in D.'
  );
};

/**
 * Caption for a combined view. Always says how much each competition
 * contributed, zero included — "League 3 played · Flex 0 played" is the
 * difference between "the Flex matches are missing" and "none have been
 * played yet" (SB-1043). Adds the outside-the-table note when it applies.
 */
export const coverageText = c => {
  if (!c) return '';
  const competitions = c.competitions || [];
  const combined = competitions.length !== 1;
  const outside = c.matches_vs_outside_table || 0;
  if (!combined && outside === 0) return '';

  const names = competitions.join(' + ') || 'all competitions';
  const parts = [];
  const byCompetition = c.counted_by_competition || {};
  const contributions = competitions
    .filter(name => name in byCompetition)
    .map(name => `${name} ${byCompetition[name]} played`);
  if (combined && contributions.length) parts.push(contributions.join(' · '));
  if (outside > 0) {
    const teams = c.teams_outside_table;
    parts.push(
      `includes ${outside} ${outside === 1 ? 'match' : 'matches'} against ` +
        `${teams} ${teams === 1 ? 'team' : 'teams'} outside this table`
    );
  }
  const suffix = combined ? ' A record, not a standing.' : '';
  return `${names} combined — ${parts.join('; ')}.${suffix}`;
};

/**
 * What to say instead of an empty table: fixtures exist and none are played,
 * or there are none for this selection.
 */
export const emptyTableText = coverage => {
  const fixtures = coverage?.fixtures ?? 0;
  if (fixtures > 0) {
    return `${fixtures} ${fixtures === 1 ? 'fixture' : 'fixtures'} scheduled, none played yet.`;
  }
  return 'No fixtures for this selection.';
};
