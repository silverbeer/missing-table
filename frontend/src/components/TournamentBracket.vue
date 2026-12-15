<template>
  <div>
    <!-- No matches in this bracket -->
    <div v-if="!hasAnyBracket" class="text-center py-10 text-fg-muted">
      No matches in this bracket yet.
    </div>

    <!-- Compact path: bracket starts deeper than R32 (e.g. SF + Final only).
         Self-scales to the populated rounds so small brackets render. -->
    <div v-else-if="!isFullBracket" class="overflow-x-auto pb-4">
      <div class="bracket-grid-compact" :style="compactGridStyle">
        <div
          v-for="(label, i) in compactLayout.headers"
          :key="`chdr-${i}`"
          class="bracket-header"
          :style="{ gridColumn: i + 1, gridRow: 1 }"
        >
          {{ label }}
        </div>
        <div
          v-for="it in compactLayout.items"
          :key="it.key"
          class="bracket-cell-compact"
          :class="{ 'is-last': it.isLastCol }"
          :style="{
            gridColumn: it.col,
            gridRow: `${it.rowStart} / span ${it.rowSpan}`,
          }"
        >
          <div v-if="it.showBridge" class="bracket-bridge"></div>
          <div class="bracket-cell-inner">
            <BracketCell
              :match="it.match"
              :is-final="it.isFinal"
              @click="$emit('match-click', it.match)"
            />
          </div>
        </div>
      </div>
    </div>

    <div v-else class="overflow-x-auto pb-4">
      <div class="bracket-grid min-w-[1080px]">
        <!-- Column headers -->
        <div
          v-for="(round, i) in ROUNDS"
          :key="`hdr-${round.key}`"
          :class="['bracket-header', `col-${i + 1}`]"
        >
          {{ round.label }}
        </div>

        <!-- R32 cells (16) -->
        <div
          v-for="(m, idx) in r32Matches"
          :key="`r32-${idx}`"
          :class="['bracket-cell', `col-1`, `r32-${idx}`]"
        >
          <BracketCell :match="m" @click="$emit('match-click', m)" />
        </div>

        <!-- Later rounds: real matches where loaded, placeholder otherwise -->
        <div
          v-for="(m, idx) in r16Cells"
          :key="`r16-${idx}`"
          :class="['bracket-cell', `col-2`, `r16-${idx}`]"
        >
          <BracketCell :match="m" @click="$emit('match-click', m)" />
        </div>
        <div
          v-for="(m, idx) in qfCells"
          :key="`qf-${idx}`"
          :class="['bracket-cell', `col-3`, `qf-${idx}`]"
        >
          <BracketCell :match="m" @click="$emit('match-click', m)" />
        </div>
        <div
          v-for="(m, idx) in sfCells"
          :key="`sf-${idx}`"
          :class="['bracket-cell', `col-4`, `sf-${idx}`]"
        >
          <BracketCell :match="m" @click="$emit('match-click', m)" />
        </div>
        <div :class="['bracket-cell', `col-5`, `final-0`]">
          <BracketCell
            :match="finalCell"
            :is-final="true"
            @click="$emit('match-click', finalCell)"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, h } from 'vue';
import { BRACKET_ROUND_ORDER } from '../utils/tournamentRounds';
import {
  BRACKET_COLUMN_HEADINGS,
  bracketScore,
  isBracketWinner,
  placeBracket,
} from '../utils/bracketLayout';

const props = defineProps({
  matches: { type: Array, required: true },
  // Match ids that are a tournament Match of the Day (SB-1560): ringed in
  // amber so the pick is findable in the bracket, not only in the banner.
  motdMatchIds: { type: Array, default: () => [] },
  // The viewer's team (SB-1986): its rows are tinted in every round, so its
  // path through the bracket reads at a glance. Null highlights nothing.
  highlightTeamId: { type: Number, default: null },
});

defineEmits(['match-click']);

// Placement (explicit order, then feeder, then id order) lives in
// utils/bracketLayout so the bracket share card (SB-2088) places matches
// exactly as this view does.
const ROUNDS = BRACKET_ROUND_ORDER.map(key => ({
  key,
  label: BRACKET_COLUMN_HEADINGS[key],
}));

const placed = computed(() => placeBracket(props.matches));
const r32Matches = computed(() => placed.value.round_of_32);
const hasAnyR32 = computed(() => r32Matches.value.some(m => m != null));

// When R32 is present we render the canonical full 32-team layout below.
// A full bracket is exactly "R32 has matches".
const isFullBracket = computed(() => hasAnyR32.value);

const r16Cells = computed(() => placed.value.round_of_16);
const qfCells = computed(() => placed.value.quarterfinal);
const sfCells = computed(() => placed.value.semifinal);
const finalCell = computed(() => placed.value.final[0]);

// ── Small-bracket (compact) layout ─────────────────────────────────────────
// The full layout above hard-seeds a 16-slot Round of 32. Tournaments whose
// playoffs are smaller than 32 teams (e.g. a 4-team Semifinal + Final) have no
// R32 matches, so the canonical grid collapses to the empty state. The compact
// path renders only the populated rounds, starting from the deepest one that
// actually has matches, and self-scales the row count to that entry round.

const roundCells = computed(() => [
  { key: 'round_of_32', label: 'Round of 32', cells: r32Matches.value },
  { key: 'round_of_16', label: 'Round of 16', cells: r16Cells.value },
  { key: 'quarterfinal', label: 'Quarter-finals', cells: qfCells.value },
  { key: 'semifinal', label: 'Semi-finals', cells: sfCells.value },
  { key: 'final', label: 'Final', cells: [finalCell.value] },
]);

// Index of the shallowest round that has at least one real match. -1 when the
// bracket is entirely empty.
const firstRoundIdx = computed(() =>
  roundCells.value.findIndex(r => r.cells.some(m => m != null))
);

const hasAnyBracket = computed(() => firstRoundIdx.value !== -1);

// Positioned cells for the compact grid. Null unless we're on the compact path
// (some bracket match exists, but no R32). Geometry mirrors the full layout:
// the entry round gets 2 rows per cell, each later round doubles its span so
// every match centers between its two feeders.
const compactLayout = computed(() => {
  if (firstRoundIdx.value <= 0) return null;
  const rounds = roundCells.value.slice(firstRoundIdx.value);
  const firstSlots = rounds[0].cells.length;
  const totalRows = firstSlots * 2;
  const nCols = rounds.length;
  const items = [];
  rounds.forEach((round, d) => {
    const slotCount = round.cells.length;
    const rowsPerCell = totalRows / slotCount;
    round.cells.forEach((m, i) => {
      items.push({
        key: `${round.key}-${i}`,
        col: d + 1,
        rowStart: 2 + i * rowsPerCell, // row 1 is the header track
        rowSpan: rowsPerCell,
        match: m,
        isFinal: round.key === 'final',
        isLastCol: d === nCols - 1,
        // Vertical bridge joins each sibling pair (2k, 2k+1); draw it on the
        // top cell of the pair. Never on the last column (the final).
        showBridge: d < nCols - 1 && i % 2 === 0,
      });
    });
  });
  return { items, totalRows, nCols, headers: rounds.map(r => r.label) };
});

const compactGridStyle = computed(() => {
  const l = compactLayout.value;
  if (!l) return '';
  return (
    `grid-template-columns: repeat(${l.nCols}, minmax(170px, 1fr));` +
    `grid-template-rows: auto repeat(${l.totalRows}, minmax(28px, 1fr));`
  );
});

// ── Inline child component for match cells ──
const BracketCell = {
  props: {
    match: { type: Object, default: null },
    isFinal: { type: Boolean, default: false },
  },
  emits: ['click'],
  setup(p, { emit }) {
    const homeWinner = computed(() => isWinner(p.match, 'home'));
    const isMine = side =>
      props.highlightTeamId != null &&
      p.match?.[`${side}_team`]?.id === props.highlightTeamId;
    const mineClass = side =>
      isMine(side)
        ? 'bg-brand-100 dark:bg-brand-900/50 rounded px-1 -mx-1'
        : '';
    const awayWinner = computed(() => isWinner(p.match, 'away'));
    const statusLabel = computed(() => {
      if (!p.match) return null;
      if (p.match.match_status === 'completed') return 'Final';
      if (['live', 'in_progress'].includes(p.match.match_status)) return 'Live';
      if (p.match.match_status === 'cancelled') return 'Cancelled';
      return null;
    });

    return () => {
      if (!p.match) {
        return h(
          'div',
          {
            class: [
              'h-full rounded-md border border-dashed border-line bg-surface-alt/50 flex items-center justify-center text-fg-muted text-xs',
              p.isFinal ? 'px-3 py-2' : 'px-2 py-1.5',
            ],
          },
          // A round not drawn yet: who plays here is to be decided.
          'TBD'
        );
      }
      const live = p.match.match_status === 'in_progress';
      const motd = props.motdMatchIds.includes(p.match.id);
      return h(
        'button',
        {
          type: 'button',
          onClick: () => emit('click', p.match),
          'data-motd': motd ? 'true' : 'false',
          'data-mine': isMine('home') || isMine('away') ? 'true' : null,
          title: motd ? 'Match of the Day' : undefined,
          class: [
            'w-full text-left rounded-md border bg-card px-2 py-1.5 shadow-sm hover:border-brand-400 transition-colors',
            live ? 'border-brand-400 animate-pulse' : 'border-line',
            motd ? 'ring-2 ring-amber-400 dark:ring-amber-500' : '',
            isMine('home') || isMine('away')
              ? 'border-brand-500 dark:border-brand-400'
              : '',
          ],
        },
        [
          // Row 1: home team
          h(
            'div',
            {
              class: [
                'flex items-center justify-between gap-2 text-xs',
                mineClass('home'),
                homeWinner.value
                  ? 'font-bold text-fg'
                  : p.match.match_status === 'completed'
                    ? 'text-fg-muted'
                    : 'text-fg',
              ],
            },
            [
              h(
                'span',
                { class: 'truncate min-w-0' },
                p.match.home_team?.name || 'TBD'
              ),
              h(
                'span',
                { class: 'font-mono tabular-nums shrink-0' },
                scoreCell(p.match, 'home')
              ),
            ]
          ),
          // Row 2: away team
          h(
            'div',
            {
              class: [
                'flex items-center justify-between gap-2 text-xs mt-0.5',
                mineClass('away'),
                awayWinner.value
                  ? 'font-bold text-fg'
                  : p.match.match_status === 'completed'
                    ? 'text-fg-muted'
                    : 'text-fg',
              ],
            },
            [
              h(
                'span',
                { class: 'truncate min-w-0' },
                p.match.away_team?.name || 'TBD'
              ),
              h(
                'span',
                { class: 'font-mono tabular-nums shrink-0' },
                scoreCell(p.match, 'away')
              ),
            ]
          ),
          // Row 3: meta (date + status)
          h(
            'div',
            {
              class:
                'mt-1 flex items-center justify-between text-[10px] text-fg-muted',
            },
            [
              h('span', null, formatMatchDate(p.match.match_date)),
              statusLabel.value
                ? h(
                    'span',
                    {
                      class: live
                        ? 'text-brand-600 font-semibold'
                        : statusLabel.value === 'Final'
                          ? 'text-green-600 font-semibold'
                          : statusLabel.value === 'Cancelled'
                            ? 'text-red-500'
                            : '',
                    },
                    statusLabel.value
                  )
                : null,
            ]
          ),
        ]
      );
    };
  },
};

// ── helpers ──

const isWinner = isBracketWinner;
const scoreCell = bracketScore;

function formatMatchDate(d) {
  if (!d) return '';
  return new Date(d + 'T00:00:00').toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
  });
}
</script>

<style scoped>
/*
 * Single-elimination 32-team bracket on a CSS grid.
 *
 * 32 row tracks let each round-cell span the right number of rows to
 * center it vertically against its parent: R32 spans 2, R16 spans 4,
 * QF spans 8, SF spans 16, Final spans 32. The connector lines are
 * drawn with ::before/::after pseudo-elements on each cell.
 */
.bracket-grid {
  display: grid;
  grid-template-columns:
    minmax(170px, 1fr) minmax(170px, 1fr) minmax(170px, 1fr)
    minmax(170px, 1fr) minmax(170px, 1fr);
  grid-template-rows: auto repeat(32, minmax(28px, 1fr));
  gap: 0;
  position: relative;
}

.bracket-header {
  grid-row: 1;
  font-size: 0.7rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: rgb(var(--color-fg-muted));
  text-align: center;
  padding-bottom: 0.5rem;
}
.col-1 {
  grid-column: 1;
}
.col-2 {
  grid-column: 2;
}
.col-3 {
  grid-column: 3;
}
.col-4 {
  grid-column: 4;
}
.col-5 {
  grid-column: 5;
}

.bracket-cell {
  position: relative;
  padding: 4px 12px 4px 4px;
  display: flex;
  align-items: center;
}
.col-2.bracket-cell,
.col-3.bracket-cell,
.col-4.bracket-cell,
.col-5.bracket-cell {
  padding-left: 12px;
}

.bracket-cell > * {
  width: 100%;
}

/* R32: rows 2..33 in pairs of 2 */
.r32-0 {
  grid-row: 2 / span 2;
}
.r32-1 {
  grid-row: 4 / span 2;
}
.r32-2 {
  grid-row: 6 / span 2;
}
.r32-3 {
  grid-row: 8 / span 2;
}
.r32-4 {
  grid-row: 10 / span 2;
}
.r32-5 {
  grid-row: 12 / span 2;
}
.r32-6 {
  grid-row: 14 / span 2;
}
.r32-7 {
  grid-row: 16 / span 2;
}
.r32-8 {
  grid-row: 18 / span 2;
}
.r32-9 {
  grid-row: 20 / span 2;
}
.r32-10 {
  grid-row: 22 / span 2;
}
.r32-11 {
  grid-row: 24 / span 2;
}
.r32-12 {
  grid-row: 26 / span 2;
}
.r32-13 {
  grid-row: 28 / span 2;
}
.r32-14 {
  grid-row: 30 / span 2;
}
.r32-15 {
  grid-row: 32 / span 2;
}

/* R16: each spans 4 rows, centered between its two R32 parents */
.r16-0 {
  grid-row: 2 / span 4;
}
.r16-1 {
  grid-row: 6 / span 4;
}
.r16-2 {
  grid-row: 10 / span 4;
}
.r16-3 {
  grid-row: 14 / span 4;
}
.r16-4 {
  grid-row: 18 / span 4;
}
.r16-5 {
  grid-row: 22 / span 4;
}
.r16-6 {
  grid-row: 26 / span 4;
}
.r16-7 {
  grid-row: 30 / span 4;
}

/* QF: each spans 8 rows */
.qf-0 {
  grid-row: 2 / span 8;
}
.qf-1 {
  grid-row: 10 / span 8;
}
.qf-2 {
  grid-row: 18 / span 8;
}
.qf-3 {
  grid-row: 26 / span 8;
}

/* SF: each spans 16 rows */
.sf-0 {
  grid-row: 2 / span 16;
}
.sf-1 {
  grid-row: 18 / span 16;
}

/* Final spans all 32 */
.final-0 {
  grid-row: 2 / span 32;
}

/* Connector lines.
 * For each cell, draw a short horizontal line going right toward the
 * next round, and a vertical line joining sibling pairs.
 *
 * Layout reference:
 *   cell ─┐
 *         │ vertical
 *   cell ─┘
 *         ── horizontal (drawn from the next column's left edge)
 */
.bracket-cell::after {
  /* Short horizontal line going right from this cell's right edge.
   * This is the "lead-out" line common to every cell except Final. */
  content: '';
  position: absolute;
  right: 0;
  top: 50%;
  width: 12px;
  height: 1px;
  background: rgb(var(--color-line));
}
.col-5.bracket-cell::after {
  display: none;
}

/*
 * Vertical "bridge" that joins two sibling cells: drawn on the top
 * cell of each pair, extending downward to the bottom cell's midpoint.
 *   For R32→R16: pair = (2k, 2k+1). Top cells: r32-0,2,4,...,14.
 *   For R16→QF: top cells: r16-0,2,4,6.
 *   For QF→SF: top cells: qf-0, qf-2.
 *   For SF→Final: top cell: sf-0.
 * Height of the bridge = vertical distance between paired-cell midpoints
 * = (rows-per-cell) × row-height. Since each pair sits in 2 × span rows,
 * the bridge spans exactly `span` rows downward (= 100% of cell height).
 */
.r32-0::before,
.r32-2::before,
.r32-4::before,
.r32-6::before,
.r32-8::before,
.r32-10::before,
.r32-12::before,
.r32-14::before,
.r16-0::before,
.r16-2::before,
.r16-4::before,
.r16-6::before,
.qf-0::before,
.qf-2::before,
.sf-0::before {
  content: '';
  position: absolute;
  right: 0;
  top: 50%;
  width: 1px;
  height: 100%;
  background: rgb(var(--color-line));
}

/* Mobile: keep the bracket usable; rely on the outer overflow-x scroll. */
@media (max-width: 768px) {
  .bracket-grid {
    grid-template-rows: auto repeat(32, minmax(34px, auto));
  }
}

/* ── Compact bracket (smaller than 32 teams) ──
 * Same visual language as the full grid, but column/row geometry is driven by
 * inline styles computed in `compactLayout` so it self-scales to the rounds
 * that are actually populated. */
.bracket-grid-compact {
  display: grid;
  gap: 0;
  position: relative;
  min-width: min-content;
}
.bracket-cell-compact {
  position: relative;
  padding: 4px 12px 4px 4px;
  display: flex;
  align-items: center;
}
.bracket-cell-compact:not(:first-child) {
  padding-left: 12px;
}
.bracket-cell-inner {
  width: 100%;
}
/* Horizontal lead-out toward the next round (every cell except the final). */
.bracket-cell-compact:not(.is-last)::after {
  content: '';
  position: absolute;
  right: 0;
  top: 50%;
  width: 12px;
  height: 1px;
  background: rgb(var(--color-line));
}
/* Vertical bridge joining a sibling pair: 100% of the (top) cell's height
 * reaches from this cell's midpoint down to its sibling's midpoint. */
.bracket-bridge {
  position: absolute;
  right: 0;
  top: 50%;
  width: 1px;
  height: 100%;
  background: rgb(var(--color-line));
}
</style>
