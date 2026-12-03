// Conference vs conference standings (SB-1971): pure helpers for the view.

// The `league` values the endpoint takes, in toggle order.
export const LEAGUE_OPTIONS = [
  { value: 'homegrown', label: 'Homegrown', short: 'HG' },
  { value: 'academy', label: 'Academy', short: 'Academy' },
  { value: 'ppp', label: 'Pro Player Pathway', short: 'PPP' },
];

// The match list's league ('Homegrown' | 'Academy' | null) -> this view's.
export function initialConferenceLeague(listLeague) {
  return listLeague === 'Academy' ? 'academy' : 'homegrown';
}

// "Northeast (Pro Player Pathway)" reads as "Northeast" inside the PPP
// table: the toggle already says which league this is.
export function shortConferenceName(name, league) {
  if (league !== 'ppp' || !name) return name;
  return name.replace(/\s*\(Pro Player Pathway\)\s*$/i, '') || name;
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

// The table's denominator, in words: what is counted and what is not.
export function coverageSentence(coverage, label) {
  if (!coverage) return '';
  const {
    counted = 0,
    total = 0,
    same_conference: same = 0,
    other_league: other = 0,
    unplaced = 0,
    qualifier = 0,
    to_play: toPlay = 0,
  } = coverage;

  const parts = [];
  if (total === 0) {
    parts.push(`No finished ${label} matches between conferences yet.`);
  } else {
    parts.push(
      `From ${counted} of ${plural(total, 'finished match', 'finished matches')} involving ${label} teams.`
    );
    const left = [];
    if (other) left.push(`${other} against another league`);
    if (unplaced) left.push(`${unplaced} against a team in no conference`);
    if (same) left.push(`${same} within one conference`);
    if (qualifier) left.push(`${qualifier} in the GA Cup qualifier`);
    if (left.length) parts.push(`Left out: ${left.join(', ')}.`);
  }
  if (toPlay) {
    parts.push(`${plural(toPlay, 'match', 'matches')} still to play.`);
  }
  return parts.join(' ');
}
