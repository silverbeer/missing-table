/**
 * IgFestPost — the square Fest post's scorer lines (SB-2097).
 */
import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import IgShareCard from '@/components/IgShareCard.vue';
import { createMockMatch } from '../helpers/matchFactories';

const match = createMockMatch({
  home_team_id: 1,
  away_team_id: 2,
  home_team_name: 'IFA',
  away_team_name: 'AC River',
  home_score: 2,
  away_score: 0,
  match_status: 'completed',
  tournament_name: '2026 MLS NEXT Fest',
});

const mountPost = props =>
  mount(IgShareCard, { props: { match, template: 'fest-post', ...props } });

const byTest = (w, id) => w.find(`[data-testid="${id}"]`);

describe('IgFestPost scorers', () => {
  it('lists a side that scored, names and minutes', () => {
    const w = mountPost({
      mode: 'result',
      events: [
        {
          id: 1,
          event_type: 'goal',
          team_id: 1,
          match_minute: 12,
          player_name: 'J. Smith',
        },
        { id: 2, event_type: 'goal', team_id: 1, match_minute: 50 },
      ],
    });
    expect(byTest(w, 'ig-fest-scorers-home').text()).toBe(
      "IFA J. Smith 12', 50'"
    );
    expect(byTest(w, 'ig-fest-scorers-away').exists()).toBe(false);
  });

  it('no lines without recorded goals, or on a preview', () => {
    expect(
      byTest(mountPost({ mode: 'result' }), 'ig-fest-scorers-home').exists()
    ).toBe(false);
    const preview = mountPost({
      mode: 'preview',
      events: [
        {
          id: 1,
          event_type: 'goal',
          team_id: 1,
          match_minute: 12,
          player_name: 'X',
        },
      ],
    });
    expect(byTest(preview, 'ig-fest-scorers-home').exists()).toBe(false);
  });
});
