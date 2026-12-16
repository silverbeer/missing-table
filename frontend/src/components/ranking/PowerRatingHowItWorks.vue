<template>
  <!--
    How the Power Rating works (SB-1811), opened from the Power Rating panel
    header. Plain language for parents; every number matches power-rating.md
    "The model", "What counts" and "Publication". The worked example is
    computed from powerRatingModel.js, so it cannot drift from the formula
    shown above it. z-[1300] like ManagerRolesView: it must sit above any
    overlay (z-[1200]) it is opened from. Teleported to <body> so no
    transformed ancestor can turn `fixed` into a clipped box.
  -->
  <Teleport to="body">
    <div
      class="fixed inset-0 z-[1300] bg-black/60 overflow-y-auto"
      role="dialog"
      aria-modal="true"
      aria-labelledby="pr-how-title"
      data-testid="pr-how-overlay"
      @click.self="$emit('close')"
    >
      <div class="min-h-full flex items-start justify-center p-3 sm:p-6">
        <article
          class="relative w-full max-w-2xl bg-card rounded-lg shadow-2xl text-fg"
          @click.stop
        >
          <button
            ref="closeButton"
            type="button"
            aria-label="Close how the Power Rating works"
            data-testid="pr-how-close"
            class="absolute top-3 right-3 z-10 inline-flex items-center justify-center w-8 h-8 rounded-full text-fg-muted hover:text-fg hover:bg-surface-alt"
            @click="$emit('close')"
          >
            ✕
          </button>

          <div class="p-5 sm:p-7 how-body">
            <h2 id="pr-how-title" class="text-xl font-bold mb-1 pr-8">
              How the Power Rating works
            </h2>
            <p class="text-fg-muted" data-testid="pr-how-source">
              {{ SOURCE_LINE }}
            </p>

            <section data-testid="pr-how-summary">
              <h3>In short</h3>
              <p>
                Every Homegrown team from U15 to U19, and every pro academy
                squad from U16 to U19, has one number, its rating. Every
                Homegrown team starts at {{ fmt(START) }}. After each match,
                points pass from one team to the other. How many depends on how
                surprising the result was: beating a stronger team earns a lot,
                beating a weaker one earns a little, and a draw against a
                stronger team earns something too. Over a season, the rating
                settles where a team's results say it belongs.
              </p>
            </section>

            <section data-testid="pr-how-match">
              <h3>What one match does</h3>
              <p>
                Before a match, the gap between the two ratings says what to
                expect. Equal teams are expected to share the points. The bigger
                the gap, the more the stronger team is expected to win:
              </p>
              <table class="how-table" data-testid="pr-how-expect">
                <thead>
                  <tr>
                    <th scope="col">Rating gap</th>
                    <th scope="col">Stronger team expected to take</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="row in expectRows"
                    :key="row.gap"
                    class="border-t border-line"
                  >
                    <td>{{ row.gap }}</td>
                    <td>{{ row.share }} of the points</td>
                  </tr>
                </tbody>
              </table>
              <p>
                After the match, a team gains if it did better than expected and
                loses if it did worse. A win counts as a full point, a draw as
                half. The other team moves by the same amount the other way, so
                points pass between the two teams. The one exception: in a
                team's first {{ PROVISIONAL_MATCHES }} rated matches its rating
                moves faster than its opponent's, as explained below.
              </p>
              <p>
                The home team gets a {{ HOME_EDGE }}-point head start in the
                expectation, because teams do better at home. Tournament
                matches, such as MLS NEXT Fest, have no home side.
              </p>
            </section>

            <section data-testid="pr-how-example">
              <h3>Two examples</h3>
              <p>
                A {{ fmt(EXAMPLE.home) }} team plays a
                {{ fmt(EXAMPLE.away) }} team at home. It is expected to take
                {{ pct(expected) }} of the points.
              </p>
              <ul>
                <li data-testid="pr-how-example-win">
                  It wins 2–0: <strong>{{ winDelta }}</strong
                  >. It was expected to win, so the gain is modest.
                </li>
                <li data-testid="pr-how-example-loss">
                  It loses 0–1: <strong>{{ lossDelta }}</strong
                  >. Losing when you were expected to win costs more.
                </li>
              </ul>
              <p data-testid="pr-how-example-upset">
                At a tournament, a {{ fmt(UPSET.team) }} team beats a
                {{ fmt(UPSET.opponent) }} team 1–0. It was expected to take only
                {{ pct(upsetExpected) }} of the points, so the win is worth
                <strong>{{ upsetDelta }}</strong
                >. Upsets move ratings the most.
              </p>
            </section>

            <section data-testid="pr-how-margin">
              <h3>How much it moves</h3>
              <ul>
                <li>
                  Every match is worth {{ K }} points, and the move is that
                  share of them the result was a surprise by. A result exactly
                  as expected moves nothing; a complete surprise moves nearly
                  all {{ K }}.
                </li>
                <li>
                  For a team's first {{ PROVISIONAL_MATCHES }} rated matches a
                  match is worth {{ K_PROVISIONAL }}. Every Homegrown team
                  starts the season at {{ fmt(START) }}, and at {{ K }} a match
                  a strong team would need most of the season to climb to its
                  level; at {{ K_PROVISIONAL }} it gets there by mid-season. The
                  price is that early matches are between teams the rating does
                  not know yet, so they can move a lot.
                </li>
                <li>
                  Winning by more counts for more: a 2-goal win moves 1.5 times
                  as much as a 1-goal win, and a win by 3 or more 1.75 times. It
                  works the same way for the losing side: losing by 2, or by 3
                  or more, costs 1.5 or 1.75 times as much.
                </li>
              </ul>
              <p class="safeguard" data-testid="pr-how-safeguard">
                Winning by more than 3 goals earns nothing extra. That is a
                deliberate choice: there is no reward for running up the score
                on youth players.
              </p>
              <details class="maths" data-testid="pr-how-maths">
                <summary>The maths</summary>
                <pre
                  class="formula bg-surface-alt text-fg"
                  data-testid="pr-how-formula"
                >
E = 1 / (1 + 10^(−(R_team − R_opp + H)/400))
new R = R + K × G × (S − E)</pre
                >
                <table class="how-table" data-testid="pr-how-table">
                  <tbody>
                    <tr>
                      <th scope="row">R</th>
                      <td>a team's rating before the match</td>
                    </tr>
                    <tr class="border-t border-line">
                      <th scope="row">H</th>
                      <td>
                        +{{ HOME_EDGE }} at home, −{{ HOME_EDGE }} away, 0 at
                        tournaments
                      </td>
                    </tr>
                    <tr class="border-t border-line">
                      <th scope="row">E</th>
                      <td>
                        the share of the points the team was expected to take
                      </td>
                    </tr>
                    <tr class="border-t border-line">
                      <th scope="row">S</th>
                      <td>
                        the result: 1 for a win, ½ for a draw, 0 for a loss
                      </td>
                    </tr>
                    <tr class="border-t border-line">
                      <th scope="row">K</th>
                      <td>
                        {{ K }} in every competition; {{ K_PROVISIONAL }} for a
                        team's first {{ PROVISIONAL_MATCHES }} rated matches
                      </td>
                    </tr>
                    <tr class="border-t border-line">
                      <th scope="row">G</th>
                      <td>
                        1 for a draw or a 1-goal margin · 1.5 for 2 goals · 1.75
                        for 3 goals or more, for the winner and the loser alike
                      </td>
                    </tr>
                  </tbody>
                </table>
              </details>
            </section>

            <section data-testid="pr-how-season">
              <h3>Which season</h3>
              <ul>
                <li>
                  The 2026-27 ratings start with the 2026 fall segment. No
                  result from last season (2025-26) is used: every Homegrown
                  team began this season at {{ fmt(START) }}, and pro academy
                  squads higher (see Pro academies).
                </li>
                <li>
                  Spring 2027 results are added as they are played, so the
                  ratings carry on through the whole season.
                </li>
                <li data-testid="pr-how-next-season">
                  Next season, 2027-28, starts from where 2026-27 ends. Players
                  move up an age group, so a team's rating moves up with them:
                  this season's U15 rating starts next season's U16, U16 starts
                  U17, and U17 starts U19. Each keeps
                  {{ pct(ROLLOVER_CARRY) }} of its distance from
                  {{ fmt(START) }}, because squads change over the summer: a
                  {{ fmt(1800) }} team starts next season at
                  {{ fmt(carriedOver(1800)) }}, and a {{ fmt(1400) }} team at
                  {{ fmt(carriedOver(1400)) }}. U15 is a new age group for every
                  squad, so U15 teams start at {{ fmt(START) }} and the U15 list
                  appears once that season's MLS NEXT Fest is played.
                </li>
              </ul>
            </section>

            <section data-testid="pr-how-counts">
              <h3>Which matches count</h3>
              <ul>
                <li>
                  Homegrown League and Flex matches, including the Pro Player
                  Pathway conferences, where pro academy squads play each other.
                </li>
                <li data-testid="pr-how-tournaments">
                  These national events: <strong>MLS NEXT Fest</strong>
                  (December 2026), and, once they are played, the
                  <strong>Generation adidas Cup</strong>, the spring
                  <strong>MLS NEXT Flex</strong> event and
                  <strong>MLS NEXT Cup</strong>. Other tournaments are not
                  rated.
                </li>
                <li>Only matches between two rated teams count.</li>
                <li>
                  A match decided on penalties counts as a draw, at its
                  regulation score, even where the table gives the winner 2
                  points.
                </li>
                <li>Forfeits are not rated: no football was played.</li>
                <li>
                  Matches against teams outside the rated Homegrown and pro
                  academy teams, such as Academy-division sides or visiting
                  clubs at tournaments, are not rated.
                </li>
                <li>
                  Pro academies (MLS club academies) are rated, so results
                  against them count. They are explained below.
                </li>
              </ul>
            </section>

            <section data-testid="pr-how-pro-academy">
              <h3>Pro academies</h3>
              <ul>
                <li>
                  Pro academy squads (MLS club academies) play in the Pro Player
                  Pathway League against other pro academies, and in a Flex
                  conference one age group up against Homegrown teams: their U15
                  squad plays U16 Flex, U16 plays U17 and U18 plays U19.
                </li>
                <li data-testid="pr-how-pro-bridge">
                  A match counts in the ratings of the age group it is played
                  at, for both sides: a Homegrown U16 team that plays a pro U15
                  squad in U16 Flex has that match rated at U16. These Flex
                  matches are the bridge between the two groups of teams.
                </li>
                <li data-testid="pr-how-pro-fest">
                  At MLS NEXT Fest their U15 squad plays U15. Its matches
                  against other pro academies count in its U16 rating, since it
                  is the same squad. A Fest match between a Homegrown U15 team
                  and a pro academy is not rated: the Homegrown side is rated at
                  U15, and the pro squad at U16.
                </li>
                <li data-testid="pr-how-pro-start">
                  Even playing up, pro academy squads win most of their matches
                  against Homegrown teams this season. Because they mostly play
                  each other, starting them level would leave their ratings too
                  low, and a Homegrown team that lost to one would be marked
                  down as for an upset. So pro academy squads start higher:
                  <strong>{{ fmt(START + PRO_START.U16) }}</strong> at U16,
                  <strong>{{ fmt(START + PRO_START.U17) }}</strong> at U17 and
                  <strong>{{ fmt(START + PRO_START.U19) }}</strong> at U19.
                  These starts are measured from this season's results, fixed
                  for the season, and measured again next season.
                </li>
                <li>
                  They are not in the Homegrown list. At U16, U17 and U19 they
                  have a list of their own, on the same rating scale.
                </li>
              </ul>
            </section>

            <section data-testid="pr-how-national">
              <h3>Comparing conferences</h3>
              <p>
                Most matches are played inside a conference, so two conferences
                can only be compared once their teams have played each other.
                MLS NEXT Fest is where that happens. A national list is shown
                only when at least 90% of the teams are connected by matches and
                every conference has at least 5 matches against other
                conferences. Until then, each conference is ranked on its own,
                because there is no evidence to compare them.
              </p>
            </section>

            <section data-testid="pr-how-badges">
              <h3>Reading the list</h3>
              <ul>
                <li>
                  <strong>Tiers</strong>, national list only:
                  <strong>Elite</strong> 1,700+,
                  <strong>Contender</strong> 1,600+ and
                  <strong>Above average</strong> 1,500+.
                </li>
                <li>
                  <strong>Provisional</strong>: fewer than
                  {{ PROVISIONAL_MATCHES }} rated matches, so the rating still
                  moves quickly.
                </li>
                <li>
                  <strong>Low cross-conference data</strong>: fewer than 3
                  matches against other conferences, so its place against teams
                  from other conferences is less certain.
                </li>
                <li>
                  <strong>Not yet ranked</strong>: a team needs 6 rated matches
                  to get a place. Until then it is listed apart, with how many
                  it has played.
                </li>
                <li>
                  <strong>Arrows</strong> show places and points moved since the
                  list a week earlier.
                </li>
                <li>
                  <strong>Strength of schedule</strong>, in a team's details, is
                  the average rating of the opponents it has played, each as it
                  stood before that match. An opponent played twice counts
                  twice.
                </li>
              </ul>
            </section>

            <section data-testid="pr-how-cadence">
              <h3>When it is updated</h3>
              <ul>
                <li>
                  Every night, at {{ updateTime }}. Each update uses every
                  result in MT at that moment, so a weekend's matches appear the
                  next morning.
                </li>
                <li>
                  Each update replays the whole season from its first match, in
                  date order. A corrected score or a late result is placed where
                  it belongs, and every rating after it is worked out again.
                </li>
                <li>
                  If no result has changed since the last update, nothing
                  changes and no new list is made.
                </li>
                <li>
                  <strong>Updated</strong>, at the top of the list, is the date
                  of the update you are looking at.
                </li>
              </ul>
            </section>
          </div>
        </article>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue';
import { formatDelta, formatRating } from '@/utils/powerRating';
import {
  HOME_EDGE,
  K,
  K_PROVISIONAL,
  PROVISIONAL_MATCHES,
  PRO_START,
  ROLLOVER_CARRY,
  START,
  carriedOver,
  expectedScore,
  ratingChange,
} from '@/utils/powerRatingModel';

const emit = defineEmits(['close']);

// power-rating.md UI → "How it works screen".
const EXAMPLE = { home: 1600, away: 1500 };
// An upset at a neutral tournament venue.
const UPSET = { team: 1500, opponent: 1700 };
// The nightly run (celery_app.py beat_schedule, 10:00 UTC), in the reader's time.
const UPDATE_UTC_HOUR = 10;

const fmt = formatRating;
const pct = v => `${Math.round(v * 100)}%`;

const expected = expectedScore(EXAMPLE.home, EXAMPLE.away, HOME_EDGE);
const example = (goalsFor, goalsAgainst) =>
  formatDelta(
    ratingChange({
      rating: EXAMPLE.home,
      opponent: EXAMPLE.away,
      home: HOME_EDGE,
      goalsFor,
      goalsAgainst,
    })
  );
const winDelta = example(2, 0);
const lossDelta = example(0, 1);

const upsetExpected = expectedScore(UPSET.team, UPSET.opponent, 0);
const upsetDelta = formatDelta(
  ratingChange({
    rating: UPSET.team,
    opponent: UPSET.opponent,
    home: 0,
    goalsFor: 1,
    goalsAgainst: 0,
  })
);

const expectRows = [0, 50, 100, 200, 300].map(gap => ({
  gap: gap === 0 ? 'None' : `${gap} points`,
  share: pct(expectedScore(1500 + gap, 1500, 0)),
}));

// "10:00 UTC (5 AM EST)": the reader's own clock, with UTC for reference.
const updateTime = (() => {
  const at = new Date(Date.UTC(2026, 0, 15, UPDATE_UTC_HOUR));
  const local = at.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  });
  return `${String(UPDATE_UTC_HOUR).padStart(2, '0')}:00 UTC (${local})`;
})();

// The whole scope, not the age group on screen: the drawer explains every
// list, and each list states its own team count (SB-2152).
const SOURCE_LINE =
  'MT Power Rating: Homegrown teams U15 to U19 and pro academies U16 to U19, from results in MT.';

const closeButton = ref(null);
const onKeydown = event => {
  if (event.key === 'Escape') emit('close');
};

onMounted(async () => {
  window.addEventListener('keydown', onKeydown);
  await nextTick();
  closeButton.value?.focus();
});
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown));
</script>

<style scoped>
.how-body h3 {
  font-size: 1rem;
  font-weight: 600;
  margin-top: 1.25rem;
  margin-bottom: 0.25rem;
}
.how-body p,
.how-body ul {
  font-size: 0.875rem;
  line-height: 1.5;
}
.how-body p + p,
.how-body p + ul,
.how-body ul + p {
  margin-top: 0.5rem;
}
.how-body ul {
  list-style: disc;
  padding-left: 1.25rem;
}
.how-body li + li {
  margin-top: 0.25rem;
}
.how-body .formula {
  margin: 0.75rem 0 0.5rem;
  padding: 0.625rem 0.75rem;
  border-radius: 0.375rem;
  font-size: 0.8125rem;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.how-body .how-table {
  width: 100%;
  margin-top: 0.75rem;
  font-size: 0.875rem;
  line-height: 1.5;
  border-collapse: collapse;
}
.how-body .how-table th {
  width: 2rem;
  padding: 0.375rem 0.5rem 0.375rem 0;
  text-align: left;
  vertical-align: top;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.how-body .how-table td {
  padding: 0.375rem 0;
  vertical-align: top;
}
.how-body .how-table thead th {
  width: auto;
  font-family: inherit;
  font-weight: 600;
}
.how-body .maths {
  margin-top: 0.75rem;
  font-size: 0.875rem;
}
.how-body .maths summary {
  cursor: pointer;
  font-weight: 500;
}
.how-body .safeguard {
  margin-top: 0.75rem;
  font-weight: 500;
}
</style>
