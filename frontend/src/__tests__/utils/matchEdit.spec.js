import { describe, expect, it } from 'vitest';
import {
  isDraw,
  newTournamentMatch,
  swapSides,
  tournamentForm,
  tournamentMatchForm,
  tournamentMatchUpdate,
} from '@/utils/adminTournaments';
import {
  dateInput,
  kickoffIso,
  localTime,
  resultText,
  scoreOrNull,
  scoreProblem,
  statusLabel,
} from '@/utils/matchEdit';

describe('scores (SB-2264)', () => {
  it('an empty box is not a nil', () => {
    expect([scoreOrNull(''), scoreOrNull(null), scoreOrNull(0)]).toEqual([
      null,
      null,
      0,
    ]);
  });

  it('wants both or neither', () => {
    expect(scoreProblem('', null)).toBeNull();
    expect(scoreProblem(0, 0)).toBeNull();
    expect(scoreProblem(1, '')).toContain('leave both empty');
    expect(scoreProblem('', '', { required: true })).toContain('both teams');
  });

  it('a scheduled 0-0 is not a result, a played one is', () => {
    const nil = { home_score: 0, away_score: 0 };
    expect(resultText({ ...nil, match_status: 'scheduled' })).toBeNull();
    expect(resultText({ ...nil, match_status: 'completed' })).toBe('0 - 0');
    expect(
      resultText({ home_score: 2, away_score: 1, match_status: 'scheduled' })
    ).toBe('2 - 1');
    expect(resultText({ home_score: null, away_score: null })).toBeNull();
  });
});

describe('days and times', () => {
  it('a kick-off survives the trip there and back', () => {
    expect(localTime(kickoffIso('2026-12-05', '00:05'))).toBe('00:05');
    expect(localTime(kickoffIso('2026-12-05', '14:30'))).toBe('14:30');
    expect(kickoffIso('2026-12-05', '')).toBeNull();
    expect(localTime(null)).toBe('');
  });

  it('a late evening is still today', () => {
    expect(dateInput(new Date(2026, 11, 5, 23, 30))).toBe('2026-12-05');
  });

  it('a status nobody set is not guessed', () => {
    expect(statusLabel('forfeit')).toBe('Forfeit');
    expect(statusLabel(undefined)).toBe('Unknown');
  });
});

describe('tournament matches', () => {
  const tournament = {
    season_id: 184,
    age_groups: [{ id: 4, name: 'U15' }],
  };

  it('start with the season and the only age group', () => {
    expect(tournamentMatchForm(null, tournament)).toMatchObject({
      season_id: 184,
      age_group_id: 4,
    });
    expect(
      tournamentMatchForm(null, {
        season_id: 184,
        age_groups: [{ id: 4 }, { id: 5 }],
      }).age_group_id
    ).toBeNull();
  });

  it('a new one names each side once: a team, or a new name', () => {
    const body = newTournamentMatch({
      ...tournamentMatchForm(null, tournament),
      home_team_id: 19,
      away_team_name: 'Visitors',
    });
    expect(body).toMatchObject({
      home_team_id: 19,
      away_team_name: 'Visitors',
    });
    expect(body).not.toHaveProperty('home_team_name');
    expect(body).not.toHaveProperty('away_team_id');
    expect(body.home_score).toBeNull();
  });

  it('a swap takes the penalties along', () => {
    const form = swapSides({
      home_score: 1,
      away_score: 1,
      home_penalty_score: 5,
      away_penalty_score: 4,
    });
    expect(tournamentMatchUpdate(form, true)).toMatchObject({
      swap_home_away: true,
      home_penalty_score: 4,
      away_penalty_score: 5,
    });
  });

  it('penalties only settle a draw', () => {
    expect(isDraw({ home_score: '', away_score: '' })).toBe(false);
    const won = { home_score: 2, away_score: 1, home_penalty_score: 5 };
    expect(tournamentMatchUpdate(won, false).home_penalty_score).toBeNull();
    expect(tournamentMatchUpdate(won, false)).not.toHaveProperty(
      'swap_home_away'
    );
  });

  it('a new tournament opens on the newest season', () => {
    const seasons = [
      { id: 3, start_date: '2025-09-01' },
      { id: 184, start_date: '2026-08-01' },
    ];
    expect(tournamentForm(null, seasons).season_id).toBe(184);
    expect(tournamentForm({ season_id: 3 }, seasons).season_id).toBe(3);
  });
});
