import { describe, it, expect } from 'vitest';
import {
  motdBannerReasons,
  motdTape,
  motdTapeHeadline,
  shortConference,
  tidyMotdCopy,
} from '@/utils/festMotd';

const side = conferences => ({ dossier: { conferences, form: [] } });
const c = (kind, name, position, over = {}) => ({
  kind,
  division: { name },
  position,
  table_size: 8,
  wins: 1,
  draws: 0,
  losses: 0,
  ppg: 3,
  no_results: false,
  ...over,
});

describe('shortConference', () => {
  it('drops the pathway tail and the league word', () => {
    expect(shortConference('Homegrown Southeast (Pro Player Pathway)')).toBe(
      'Southeast'
    );
    expect(shortConference('Academy Florida')).toBe('Florida');
    expect(shortConference('')).toBeNull();
  });
});

describe('motdTape', () => {
  it('prefers the pathway table for a PPP pick and the league table otherwise', () => {
    const m = {
      home: side([
        c('league', 'Homegrown Frontier', 4),
        c('pathway', 'Homegrown Southeast (Pro Player Pathway)', 1),
      ]),
      away: side([c('league', 'Homegrown Northeast', 2)]),
    };
    expect(motdTape(m, 'pro_player_pathway').home.position).toBe(1);
    expect(motdTape(m, 'showcase').home.position).toBe(4);
  });

  it('skips a table without results', () => {
    const m = {
      home: side([
        c('league', 'Homegrown Frontier', null, { no_results: true }),
        c('pathway', 'X', 2),
      ]),
      away: side([]),
    };
    expect(motdTape(m, 'showcase').home.position).toBe(2);
    expect(motdTape(m, 'showcase').away).toMatchObject({
      position: null,
      record: null,
      ppg: null,
      form: [],
    });
  });

  it('is null when there is nothing to draw', () => {
    expect(motdTape(null)).toBeNull();
    expect(motdTape({ error: { kind: 'unavailable' } })).toBeNull();
    expect(motdTape({ home: side([]), away: side([]) })).toBeNull();
  });
});

describe('motdTapeHeadline', () => {
  const t = (a, b) => ({ home: { position: a }, away: { position: b } });
  it('says why the pair stands out, from the tables alone', () => {
    expect(motdTapeHeadline(t(1, 1))).toBe('Both lead their conference');
    expect(motdTapeHeadline(t(1, 3))).toBe('Both top 3 in their conference');
    expect(motdTapeHeadline(t(1, 4))).toBeNull();
    expect(motdTapeHeadline(t(1, null))).toBeNull();
  });
});

describe('tidyMotdCopy / motdBannerReasons', () => {
  it('drops the stage prefix and tails', () => {
    expect(tidyMotdCopy('AD Cup MOTD: A meets B', 'AD Cup')).toBe('A meets B');
    expect(tidyMotdCopy('MOTD: A meets B')).toBe('A meets B');
  });

  it('keeps a slot line that says more than the slot', () => {
    const out = motdBannerReasons(['U17 AD Cup', 'U17 AD Cup, Bracket A'], {
      ageGroup: 'U17',
      stageLabel: 'AD Cup',
    });
    expect(out).toEqual(['U17 AD Cup, Bracket A']);
  });

  it('keeps conference-best lines beside the panel', () => {
    const out = motdBannerReasons(
      [
        'Queen City Mutiny FC: conference-best attack in Homegrown Southeast, 3.50 goals per game over 4 games',
      ],
      { tapeShown: true }
    );
    expect(out).toHaveLength(1);
  });
});
