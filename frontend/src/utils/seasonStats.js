import { byDateThenKickoff } from '@/utils/matchRow';

const FALL_MONTHS = [8, 9, 10, 11, 12];

/**
 * One team's record from its matches: totals, the Fall and Spring segments and
 * the last five results, oldest first. Only completed matches up to `now`
 * count; the caller has already applied the filters on screen.
 */
export const seasonStats = (matches, teamId, now = new Date()) => {
  const stats = {
    matchesPlayed: 0,
    wins: 0,
    draws: 0,
    losses: 0,
    goalsFor: 0,
    goalsAgainst: 0,
    goalDifference: 0,
    points: 0,
    fallWins: 0,
    fallDraws: 0,
    fallLosses: 0,
    springWins: 0,
    springDraws: 0,
    springLosses: 0,
    hasFallGames: false,
    hasSpringGames: false,
    lastFive: [],
  };
  const results = [];

  const played = (matches || [])
    .filter(
      match =>
        match.match_status === 'completed' && new Date(match.match_date) <= now
    )
    .sort(byDateThenKickoff);

  for (const match of played) {
    const isHome = match.home_team_id === teamId;
    if (!isHome && match.away_team_id !== teamId) continue;

    const scored = isHome ? match.home_score : match.away_score;
    const conceded = isHome ? match.away_score : match.home_score;
    stats.matchesPlayed++;
    stats.goalsFor += scored;
    stats.goalsAgainst += conceded;

    const [result, total] =
      scored > conceded
        ? ['W', 'Wins']
        : scored < conceded
          ? ['L', 'Losses']
          : ['D', 'Draws'];
    stats[total.toLowerCase()]++;

    const fall = FALL_MONTHS.includes(
      new Date(match.match_date).getMonth() + 1
    );
    stats[fall ? 'hasFallGames' : 'hasSpringGames'] = true;
    stats[`${fall ? 'fall' : 'spring'}${total}`]++;
    results.push(result);
  }

  stats.lastFive = results.slice(-5);
  stats.goalDifference = stats.goalsFor - stats.goalsAgainst;
  stats.points = stats.wins * 3 + stats.draws;
  return stats;
};
