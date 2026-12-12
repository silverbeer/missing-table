/**
 * The Fest Team Schedule share card (SB-1917): one team's Fest matches at one
 * age group, as a preview before a ball is kicked, a running record while the
 * Fest is on, and a recap once every match is final. Pure functions only; the
 * share modal fetches, the card draws.
 */
import { festKickoff } from './festCard';
import { SHOOTOUT_ROUNDS } from './tournamentRounds';

/** Statuses whose score is final and counts toward the record. */
const FINAL = new Set(['completed', 'forfeit']);

const isFinal = m =>
  FINAL.has(m?.match_status) && m.home_score != null && m.away_score != null;
const isLive = m => m?.match_status === 'live';

/** A match row's id for the team, or null when the team is not playing. */
const sideOf = (match, teamId) => {
  if (match?.home_team?.id === teamId) return 'home';
  if (match?.away_team?.id === teamId) return 'away';
  return null;
};

/**
 * "NSH"-style initials for a crest that has no logo. Club suffixes are left
 * out so "Nashville SC" reads NSH-ish rather than "NS".
 */
export function opponentInitials(name) {
  const words = String(name || '')
    .split(/\s+/)
    .filter(w => w && !/^(fc|sc|cf|ac|the)$/i.test(w));
  if (!words.length) return '?';
  if (words.length === 1) return words[0].slice(0, 3).toUpperCase();
  return words
    .map(w => w[0])
    .join('')
    .slice(0, 3)
    .toUpperCase();
}

/**
 * Whether the match's tournament scores a level match's shootout, winner 2 /
 * loser 1 (SB-2122, MLS NEXT Fest): the row's `tournament_shootout_points`,
 * set by the API on every tournament match row.
 */
export const scoresShootouts = m => m?.tournament_shootout_points === true;

/**
 * The team's result in one final match: W/D/L from its own side, the score
 * with its goals first, and the shootout when a level match went to one.
 *
 * In a tournament that scores shootouts (SB-2122) a level match with both PK
 * scores is a W or an L, whatever the round, and the shootout reads
 * "5–4 PK". A level match with no shootout recorded is a draw there too, as
 * the source reports it.
 */
export function teamResult(match, teamId) {
  const side = sideOf(match, teamId);
  if (!side || !(isFinal(match) || isLive(match))) return null;
  const own = side === 'home' ? match.home_score : match.away_score;
  const opp = side === 'home' ? match.away_score : match.home_score;
  const ownPens =
    side === 'home' ? match.home_penalty_score : match.away_penalty_score;
  const oppPens =
    side === 'home' ? match.away_penalty_score : match.home_penalty_score;
  // Only a knockout is decided on penalties. A group game that went to a
  // shootout (the GA Cup's bonus point) is still a draw (SB-1918) — unless
  // the tournament scores shootouts (SB-2122).
  const shootoutPoints = scoresShootouts(match);
  const shootout =
    own === opp &&
    ownPens != null &&
    oppPens != null &&
    (shootoutPoints || SHOOTOUT_ROUNDS.has(match.tournament_round));
  let letter = own > opp ? 'W' : own < opp ? 'L' : 'D';
  if (shootout && ownPens !== oppPens) letter = ownPens > oppPens ? 'W' : 'L';
  const pensWord = shootoutPoints ? 'PK' : 'pens';
  return {
    letter,
    score: `${own}–${opp}`,
    pens: shootout ? `${ownPens}–${oppPens} ${pensWord}` : null,
    shootoutPoints,
    live: isLive(match),
    own,
    opp,
  };
}

const kickoffTime = m => {
  const t = Date.parse(m?.scheduled_kickoff || '');
  if (!Number.isNaN(t)) return t;
  const d = Date.parse(`${m?.match_date || ''}T12:00:00Z`);
  return Number.isNaN(d) ? Infinity : d;
};

/** "Field 20" from "Arizona Athletic Grounds - Field 20"; null if none. */
export function fieldOf(location) {
  const parts = String(location ?? '')
    .split(/\s+-\s+|\s*·\s*/)
    .map(p => p.trim())
    .filter(Boolean);
  const field = parts.reverse().find(p => /^(field|pitch)\b/i.test(p));
  return field || null;
}

/** A knockout round's label ("Round of 16"); null for group games. */
const stageLabel = m => {
  const round = m?.tournament_round;
  if (!round || round === 'group_stage') return null;
  return m.stage_label || round.replace(/_/g, ' ');
};

/**
 * One row per match, in kickoff order. `tournamentLocation` is the
 * tournament's venue, which sets the kickoff time zone (the match rows from
 * the tournament list do not carry it).
 */
export function scheduleRows(matches, teamId, tournamentLocation = null) {
  const rows = (matches || [])
    .filter(m => sideOf(m, teamId))
    .slice()
    .sort((a, b) => kickoffTime(a) - kickoffTime(b))
    .map(m => {
      const side = sideOf(m, teamId);
      const opponent = side === 'home' ? m.away_team : m.home_team;
      const opponentClub =
        side === 'home' ? m.away_team_club : m.home_team_club;
      const k = festKickoff({ ...m, tournament_location: tournamentLocation });
      const result = teamResult(m, teamId);
      return {
        id: m.id,
        day: k.day,
        date: k.date,
        time: k.time,
        isHome: side === 'home',
        vs: side === 'home' ? 'VS' : '@',
        opponent: {
          name: opponent?.name || 'TBD',
          logoUrl: opponentClub?.logo_url || null,
          initials: opponentInitials(opponent?.name),
        },
        stage: stageLabel(m),
        field: fieldOf(m.location),
        status: result?.live ? 'live' : result ? 'final' : 'upcoming',
        result,
        shootoutPoints: scoresShootouts(m),
        isNext: false,
      };
    });
  const next = rows.find(r => r.status !== 'final');
  if (next && rows.some(r => r.status === 'final')) next.isNext = true;
  return rows;
}

/**
 * Which card to draw: 'preview' before any result, 'recap' once every match
 * is final, 'progress' in between. A live match counts as not yet final.
 */
export function schedulePhase(rows) {
  const finals = (rows || []).filter(r => r.status === 'final').length;
  if (!finals) return 'preview';
  return finals === rows.length ? 'recap' : 'progress';
}

/**
 * "2-0" (W-L) when the rows' tournament scores shootouts (SB-2122) and the
 * team has no draw; "1-1-0" (W-D-L) otherwise. A draw is never hidden: a
 * level match with no shootout recorded stays a D, and then so does the D
 * column. `label` is the record's caption.
 */
export function recordFormat(record, rows) {
  const r = record || { w: 0, d: 0, l: 0 };
  if ((rows || []).some(row => row.shootoutPoints) && !r.d) {
    return { text: `${r.w}-${r.l}`, label: 'W · L' };
  }
  return { text: `${r.w}-${r.d}-${r.l}`, label: 'W · D · L' };
}

/** W-D-L and goals over the final matches only. */
export function scheduleRecord(rows) {
  const out = { w: 0, d: 0, l: 0, gf: 0, ga: 0, played: 0 };
  for (const r of rows || []) {
    if (r.status !== 'final') continue;
    out.played += 1;
    out[r.result.letter.toLowerCase()] += 1;
    out.gf += r.result.own;
    out.ga += r.result.opp;
  }
  return out;
}

export function scheduleEyebrow(phase, rows) {
  if (phase === 'recap') return 'Fest recap';
  if (phase === 'progress') {
    const played = rows.filter(r => r.status === 'final').length;
    return `Fest so far · ${played} of ${rows.length}`;
  }
  return 'Fest schedule';
}

export const ordinal = n => {
  const mod100 = n % 100;
  const suffix =
    mod100 >= 11 && mod100 <= 13
      ? 'th'
      : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th';
  return `${n}${suffix}`;
};

/**
 * The team's finish in its group, from that group's matches: points, then
 * goal difference, then goals for. Only when every match in the group is
 * final; a table with games still to play is not a finish. Null otherwise,
 * or when the team is not in it. Where the tournament scores shootouts
 * (SB-2122) a level match's shootout is 2 to its winner, 1 to its loser.
 */
export function groupFinish(groupMatches, teamId) {
  const ms = groupMatches || [];
  if (!ms.length || !ms.every(isFinal)) return null;
  const table = new Map();
  const row = id => {
    if (!table.has(id)) table.set(id, { id, pts: 0, gd: 0, gf: 0 });
    return table.get(id);
  };
  for (const m of ms) {
    const h = row(m.home_team.id);
    const a = row(m.away_team.id);
    h.gf += m.home_score;
    a.gf += m.away_score;
    h.gd += m.home_score - m.away_score;
    a.gd += m.away_score - m.home_score;
    const hp = m.home_penalty_score;
    const ap = m.away_penalty_score;
    if (m.home_score > m.away_score) h.pts += 3;
    else if (m.home_score < m.away_score) a.pts += 3;
    else if (scoresShootouts(m) && hp != null && ap != null && hp !== ap) {
      h.pts += hp > ap ? 2 : 1;
      a.pts += hp > ap ? 1 : 2;
    } else {
      h.pts += 1;
      a.pts += 1;
    }
  }
  const sorted = [...table.values()].sort(
    (x, y) => y.pts - x.pts || y.gd - x.gd || y.gf - x.gf
  );
  const index = sorted.findIndex(r => r.id === teamId);
  if (index < 0) return null;
  return { position: index + 1, size: sorted.length };
}

/** The team's group-stage group, from its group matches. */
export function teamGroup(matches, teamId) {
  const m = (matches || []).find(
    x =>
      sideOf(x, teamId) &&
      x.tournament_group &&
      (!x.tournament_round || x.tournament_round === 'group_stage')
  );
  return m?.tournament_group || null;
}

/**
 * The team's top scorers across the Fest, from logged goal events. Null when
 * no goal for the team was logged: most teams log none, and an empty list
 * would read as "nobody scored", which the score line contradicts.
 */
export function topScorers(events, teamId, limit = 3) {
  const goals = (events || []).filter(
    e => e?.event_type === 'goal' && e.team_id === teamId
  );
  if (!goals.length) return null;
  const counts = new Map();
  for (const e of goals) {
    const key =
      e.player_id != null ? `id:${e.player_id}` : `name:${e.player_name}`;
    const cur = counts.get(key) || { name: e.player_name || null, goals: 0 };
    cur.goals += 1;
    counts.set(key, cur);
  }
  const named = [...counts.values()].filter(s => s.name);
  if (!named.length) return null;
  return named
    .sort((a, b) => b.goals - a.goals || a.name.localeCompare(b.name))
    .slice(0, limit);
}

/** Row density by match count: more matches, tighter rows. */
export function rowDensity(count) {
  if (count <= 4) return 'roomy';
  if (count <= 6) return 'compact';
  return 'tight';
}
