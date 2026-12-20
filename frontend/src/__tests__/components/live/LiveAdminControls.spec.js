/**
 * The card, goal and start dialogs of live scoring: who can be picked, when a
 * name is typed instead (SB-117), the assist rules (SB-432) and the minutes a
 * half starts from (SB-646).
 */
import { describe, expect, it } from 'vitest';
import { AWAY, HOME, mountControls } from './controls';

const squad = [
  { id: 10, jersey_number: 9, display_name: 'Scorer Nine' },
  { id: 11, jersey_number: 8, display_name: 'Assister Eight' },
  { id: 12, jersey_number: 14, display_name: '#14' },
];
const typedName = '[data-testid="card-player-name"]';

describe('recording a card', () => {
  const open = async (teamId, props) => {
    const c = mountControls(props);
    await c.tap('add-card');
    await c.tap(`team-${teamId}`);
    return c;
  };

  it('takes a typed name for a team with no squad', async () => {
    const c = await open(AWAY);
    expect(c.w.text()).toContain('No squad available');
    expect(c.off('confirm-card')).toBe(true);
    await c.fill(typedName, ' Keeper 1 ');
    await c.tap('red_card');
    await c.fill('#card-message', 'Dangerous foul');
    await c.tap('confirm-card');
    expect(c.sent('post-card')).toEqual([
      {
        teamId: AWAY,
        playerId: null,
        playerName: 'Keeper 1',
        cardType: 'red_card',
        message: 'Dangerous foul',
      },
    ]);
    expect(c.has('card-dialog')).toBe(false);
  });

  it('takes a squad player', async () => {
    const c = await open(HOME, { squad });
    expect(c.has('card-player-name')).toBe(false);
    expect(c.options('#card-player')).toEqual([
      'Select player...',
      '#9 Scorer Nine',
      '#8 Assister Eight',
      '#14',
      'Other (type name)',
    ]);
    expect(c.off('confirm-card')).toBe(true);
    await c.fill('#card-player', 10);
    await c.tap('confirm-card');
    expect(c.sent('post-card')[0]).toMatchObject({
      playerId: 10,
      playerName: null,
      cardType: 'yellow_card',
      message: null,
    });
  });

  it('takes a typed name beside a squad with "Other"', async () => {
    const c = await open(HOME, { squad });
    await c.fill('#card-player', 'other');
    expect(c.off('confirm-card')).toBe(true);
    await c.fill(typedName, 'Sub 99');
    await c.tap('confirm-card');
    expect(c.sent('post-card')[0]).toMatchObject({
      playerId: null,
      playerName: 'Sub 99',
    });
  });

  it('forgets a typed name once its box is gone', async () => {
    const c = await open(HOME, { squad });
    await c.fill('#card-player', 'other');
    await c.fill(typedName, 'Sub 99');
    c.w.find('#card-player').element.selectedIndex = 0;
    await c.w.find('#card-player').trigger('change');
    expect(c.off('confirm-card')).toBe(true);
  });

  it('starts empty the next time, and Cancel sends nothing', async () => {
    const c = await open(HOME, { squad });
    await c.fill('#card-player', 10);
    await c.tap('modal-close');
    await c.tap('add-card');
    expect(c.w.find('#card-player').exists()).toBe(false);
    expect(c.sent('post-card')).toBeUndefined();
  });
});

describe('recording a goal', () => {
  const open = async () => {
    const c = mountControls({ squad });
    await c.tap('add-goal');
    await c.tap(`team-${HOME}`);
    return c;
  };
  const assists = c => c.w.find('#goal-assist').exists();

  it('offers an assist only for a squad scorer, and never to the scorer', async () => {
    const c = await open();
    expect(assists(c)).toBe(false);
    await c.fill('#goal-scorer', 10);
    expect(c.options('#goal-assist')).toEqual([
      'No assist',
      '#8 Assister Eight',
      '#14',
    ]);
    await c.fill('#goal-scorer', 'other');
    expect(assists(c)).toBe(false);
  });

  it('sends the scorer and the assist', async () => {
    const c = await open();
    await c.fill('#goal-scorer', 10);
    await c.fill('#goal-assist', 11);
    await c.tap('confirm-goal');
    expect(c.sent('post-goal')).toEqual([
      {
        teamId: HOME,
        playerId: 10,
        playerName: 'Scorer Nine',
        assistPlayerId: 11,
        message: null,
      },
    ]);
    expect(c.has('goal-dialog')).toBe(false);
  });

  it('sends no assist when none is chosen', async () => {
    const c = await open();
    await c.fill('#goal-scorer', 12);
    await c.tap('confirm-goal');
    expect(c.sent('post-goal')[0]).toMatchObject({
      playerName: '#14',
      assistPlayerId: null,
    });
  });

  it('drops the assist when the assister becomes the scorer', async () => {
    const c = await open();
    await c.fill('#goal-scorer', 10);
    await c.fill('#goal-assist', 11);
    await c.fill('#goal-scorer', 11);
    await c.tap('confirm-goal');
    expect(c.sent('post-goal')[0]).toMatchObject({
      playerId: 11,
      assistPlayerId: null,
    });
  });

  it('sends no assist for a typed scorer, even if one was picked first', async () => {
    const c = await open();
    await c.fill('#goal-scorer', 10);
    await c.fill('#goal-assist', 11);
    await c.fill('#goal-scorer', 'other');
    await c.fill('[data-testid="goal-scorer-name"]', 'Trialist 99');
    await c.tap('confirm-goal');
    expect(c.sent('post-goal')[0]).toMatchObject({
      playerId: null,
      playerName: 'Trialist 99',
      assistPlayerId: null,
    });
  });

  it('starts over when the team changes', async () => {
    const c = await open();
    await c.fill('#goal-scorer', 10);
    await c.tap(`team-${AWAY}`);
    expect(c.off('confirm-goal')).toBe(true);
    expect(c.w.text()).toContain('No squad available');
  });

  it('still takes a typed name when the squads cannot be read', async () => {
    const c = mountControls({
      fetchRosters: () => Promise.reject(new Error('offline')),
    });
    await c.tap('add-goal');
    await c.tap(`team-${HOME}`);
    await c.fill('[data-testid="goal-scorer-name"]', 'Nine');
    expect(c.off('confirm-goal')).toBe(false);
  });
});

describe('starting the match', () => {
  const open = async age_group_name => {
    const c = mountControls({
      matchPeriod: 'Not Started',
      match: { age_group_name },
    });
    await c.tap('start-match');
    return c;
  };

  it('starts from the minutes the age group plays', async () => {
    const c = await open('U13');
    expect(c.get('half-minutes').element.value).toBe('35');
    expect(
      c.w.findAll('[data-testid="half-preset"]').map(b => b.text())
    ).toEqual(['35 (U13)', '40 (U14)', '45 (U15+)']);
  });

  it('lets a tournament play shorter halves, within reason', async () => {
    const c = await open('U15');
    await c.fill('[data-testid="half-minutes"]', '19');
    expect(c.off('confirm-start-match')).toBe(true);
    await c.fill('[data-testid="half-minutes"]', '30');
    expect(c.w.text()).toContain('60 min total');
    await c.tap('confirm-start-match');
    expect(c.sent('update-clock')).toEqual([
      { action: 'start_first_half', half_duration: 30 },
    ]);
  });
});
