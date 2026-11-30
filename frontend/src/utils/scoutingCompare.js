/**
 * The Scouting tab's head-to-head rows (SB-1906): both teams' main tables,
 * row by row, the way a tale of the tape reads.
 *
 * Fest teams come from different conferences, so a row compares two numbers
 * that each mean "inside my own table"; the panel says so. Absent stays
 * absent: a side with no value renders "—", never 0, and is never called
 * better or worse.
 */

/** "—" for absent, never 0: a team nobody measured has no value. */
export const fmt = v => (v == null ? '—' : v);
export const perGame = v => (v == null ? '—' : Number(v).toFixed(1));

export const ordinal = n => {
  const mod100 = n % 100;
  const suffix =
    mod100 >= 11 && mod100 <= 13
      ? 'th'
      : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th';
  return `${n}${suffix}`;
};

const KIND_LABELS = { flex: 'Flex', pathway: 'Pro Player Pathway' };

/** "Pro Player Pathway", "Flex", or the league's own name. */
export const kindLabel = line =>
  KIND_LABELS[line?.kind] || line?.league || line?.competition || 'League';

/**
 * A conference's name without the league it already sits under: "Northeast",
 * not "Northeast (Pro Player Pathway)" next to "Pro Player Pathway".
 */
export const conferenceName = line => {
  const name = line?.division?.name || '';
  const suffix = ` (${kindLabel(line)})`;
  return name.endsWith(suffix) ? name.slice(0, -suffix.length) : name;
};

/**
 * The table a team is measured in first: its league (Homegrown, Academy, Pro
 * Player Pathway) when it has one, else its first conference. Null without any.
 */
export const primaryLine = dossier => {
  const lines = dossier?.conferences || [];
  return lines.find(l => l.kind !== 'flex') || lines[0] || null;
};

/** Every conference line but the primary one, in the API's order. */
export const otherLines = dossier => {
  const primary = primaryLine(dossier);
  return (dossier?.conferences || []).filter(l => l !== primary);
};

export const positionText = line =>
  line?.position == null
    ? '—'
    : `${ordinal(line.position)} of ${fmt(line.table_size)}`;

export const recordText = line =>
  !line || line.no_results || line.wins == null
    ? '—'
    : `${fmt(line.wins)}-${fmt(line.draws)}-${fmt(line.losses)}`;

const number = v => (v == null || Number.isNaN(Number(v)) ? null : Number(v));

/** Bar widths for two values, the larger one full; null when either is absent. */
const bars = (a, b) => {
  if (a == null || b == null) return null;
  const max = Math.max(a, b);
  if (max <= 0) return { home: 0, away: 0 };
  return {
    home: Math.round((a / max) * 100),
    away: Math.round((b / max) * 100),
  };
};

/** Which side reads better, only when both have a value and they differ. */
const better = (a, b, higherIsBetter) => {
  if (a == null || b == null || a === b) return null;
  return a > b === higherIsBetter ? 'home' : 'away';
};

/**
 * Rows for the two primary lines (either may be null). Each row:
 * `{ key, label, home, away, better, bars }`; `better` and `bars` are null
 * whenever a comparison would rest on an absent value.
 */
export function compareRows(home, away) {
  const gf = [number(home?.gf_per_game), number(away?.gf_per_game)];
  const ga = [number(home?.ga_per_game), number(away?.ga_per_game)];
  return [
    {
      key: 'position',
      label: 'Position',
      home: positionText(home),
      away: positionText(away),
      better: null,
      bars: null,
    },
    {
      key: 'record',
      label: 'W-D-L',
      home: recordText(home),
      away: recordText(away),
      better: null,
      bars: null,
    },
    {
      key: 'gf',
      label: 'Goals for / game',
      home: perGame(gf[0]),
      away: perGame(gf[1]),
      better: better(gf[0], gf[1], true),
      bars: bars(gf[0], gf[1]),
    },
    {
      key: 'ga',
      label: 'Goals against / game',
      home: perGame(ga[0]),
      away: perGame(ga[1]),
      better: better(ga[0], ga[1], false),
      bars: bars(ga[0], ga[1]),
    },
  ];
}

/**
 * The context chips for one team: playing up or down, a pro academy whose
 * league sits a year up (SB-1900), a small sample.
 */
export function dossierLabels(dossier) {
  const flags = dossier?.flags || [];
  const context = dossier?.context;
  const out = [];
  if (flags.includes('playing_up')) {
    const from = context?.season_age_group?.name;
    let label = from ? `Playing up from ${from}` : 'Playing up';
    if (flags.includes('playing_up_inferred')) label += ' (inferred)';
    out.push(label);
  }
  if (flags.includes('playing_down')) out.push('Older age group');
  if (flags.includes('league_age_up')) {
    const at = context?.season_age_group?.name;
    out.push(
      at ? `Pro academy · league at ${at}` : 'Pro academy · league a year up'
    );
  }
  if (flags.includes('low_sample')) out.push('Small sample');
  return out;
}
