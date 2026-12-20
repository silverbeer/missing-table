import { describe, expect, it } from 'vitest';
import { parseSquadList } from '@/utils/squad';

describe('parseSquadList (SB-2254)', () => {
  it('reads numbers, with or without names', () => {
    expect(parseSquadList('1\n\n 7 , Smith, Gabe\n10, Jones')).toEqual({
      players: [
        { jersey_number: 1 },
        { jersey_number: 7, last_name: 'Smith', first_name: 'Gabe' },
        { jersey_number: 10, last_name: 'Jones' },
      ],
      unread: [],
    });
  });

  it('hands back what it could not use', () => {
    const lines = ['0', '100', '7b', 'Smith, 7', '9, Again'];
    expect(parseSquadList(['9', ...lines].join('\n'))).toEqual({
      players: [{ jersey_number: 9 }],
      unread: lines,
    });
  });
});
