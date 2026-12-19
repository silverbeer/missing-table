<template>
  <div class="subs-overlay" data-testid="subs-panel" @click.self="cancel">
    <div class="subs-sheet">
      <h3 class="subs-title">
        {{ switching ? 'Switch positions' : 'Subs' }}
      </h3>

      <div class="team-tabs">
        <button
          v-for="t in teams"
          :key="t.id"
          :class="['tab-button', { active: t.id === team?.id }]"
          @click="selectTeam(t.id)"
        >
          {{ t.name
          }}<template v-if="netFor(t).length">
            ({{ netFor(t).length }})</template
          >
        </button>
      </div>

      <div v-if="loading" class="subs-hint">Loading lineups...</div>
      <div v-else-if="loadError" class="subs-error">{{ loadError }}</div>
      <p v-else-if="team && !team.pitch" class="subs-hint no-lineup">
        No lineup saved for {{ team.name }}. Set the starting XI in Lineup first
        — {{ switching ? 'positions' : 'subs' }} are tracked against it.
      </p>

      <template v-else-if="team">
        <p
          v-if="switching"
          class="subs-hint switch-hint"
          data-testid="switch-hint"
          aria-live="polite"
        >
          <template v-if="firstPick"
            >{{ tag(shown[firstPick]) }} ({{ firstPick }}) — now tap who to
            switch with.</template
          >
          <template v-else>Tap two players to switch them.</template>
        </p>
        <p v-else class="subs-hint">
          Tap a player to sub them off or move them to another position.
        </p>
        <!-- A sending-off (SB-2117): the team plays short, and says so. -->
        <p
          v-if="vacatedCodes.length"
          class="short-handed"
          data-testid="short-handed"
        >
          {{ Object.keys(shown).length }} on the pitch — sent off:
          {{ vacatedCodes.map(c => tag(gaps[c])).join(', ') }}
        </p>

        <ul :class="['slot-list', { 'two-up': switching }]">
          <li v-for="code in slotCodes" :key="code">
            <div
              v-if="shown[code] === undefined && !firstPick"
              class="slot sent-off"
              :data-testid="`slot-${code}`"
            >
              <span class="slot-code">{{ code }}</span>
              <span class="slot-player">Sent off</span>
              <span class="slot-mark">{{ tag(gaps[code]) }}</span>
            </div>
            <button
              v-else
              type="button"
              :class="[
                'slot',
                {
                  changed: marks.changed.has(code),
                  picked: firstPick === code,
                  'sent-off': shown[code] === undefined,
                },
              ]"
              :data-testid="`slot-${code}`"
              :aria-pressed="switching ? firstPick === code : undefined"
              @click="switching ? switchSlot(code) : openSlot(code)"
            >
              <span class="slot-code">{{ code }}</span>
              <span class="slot-player">{{
                shown[code] === undefined ? 'empty' : tag(shown[code])
              }}</span>
              <span v-if="marks.cameOnFor[code] !== undefined" class="slot-mark"
                >off {{ tag(marks.cameOnFor[code]) }}</span
              >
              <span v-if="marks.movedFrom[code]" class="slot-mark"
                >from {{ marks.movedFrom[code] }}</span
              >
            </button>
          </li>
        </ul>

        <ul v-if="teamNet.length" class="staged-list" data-testid="staged">
          <li v-for="(change, i) in teamNet" :key="i">
            {{ describe(change) }}
          </li>
        </ul>
        <button
          v-if="(historyByTeam[team.id] || []).length"
          type="button"
          class="undo-button"
          data-testid="undo-last"
          @click="undoLast"
        >
          Undo last
        </button>
      </template>

      <p v-if="error" class="subs-error" data-testid="subs-error">
        {{ error }}
      </p>

      <div class="subs-footer">
        <!-- The sub is already staged; this only matters when the player who
             made way stays on somewhere else (SB-2201). -->
        <div v-if="displaced" class="stays-on" data-testid="stays-on">
          <p class="stays-on-title">
            {{ tag(displaced.inId) }} on at {{ displaced.at }}.
            <strong>{{ tag(displaced.outId) }} goes off</strong>, or stays on
            at:
          </p>
          <div class="stays-on-grid">
            <button
              v-for="code in displaced.codes"
              :key="code"
              type="button"
              class="pick-option swap"
              :data-testid="`stay-${code}`"
              :aria-label="`${tag(displaced.outId)} stays on at ${code}, ${tag(shown[code])} goes off`"
              @click="
                setStaged(keepOn(teamStaged, team.pitch, displaced.inId, code))
              "
            >
              <strong>{{ code }}</strong>
              <span>{{ jersey(shown[code]) }}</span>
            </button>
          </div>
        </div>

        <div class="subs-actions">
          <button
            type="button"
            class="cancel-button"
            :disabled="saving"
            @click="cancel"
          >
            Cancel
          </button>
          <button
            type="button"
            class="submit-button"
            data-testid="confirm-subs"
            :disabled="pending === 0 || saving"
            @click="confirm"
          >
            {{
              saving
                ? 'Saving...'
                : pending
                  ? `Confirm (${pending})`
                  : 'Confirm'
            }}
          </button>
        </div>
      </div>
    </div>

    <!-- Who comes on, or who to swap with, for the tapped slot -->
    <div
      v-if="pickSlot && here !== undefined"
      class="subs-overlay picker"
      data-testid="slot-picker"
      @click.self="pickSlot = null"
    >
      <div class="subs-sheet">
        <h4 class="picker-title">
          ON for {{ tag(pickedSub ? pickedSub.outId : here) }} ({{ pickSlot }})
        </h4>
        <button
          v-if="pickedSub"
          type="button"
          class="pick-option undo"
          data-testid="unstage-sub"
          @click="set(unstageSub(teamStaged, team.pitch, pickSlot))"
        >
          Undo — keep {{ tag(pickedSub.outId) }}
        </button>
        <div class="bench-grid">
          <button
            v-for="p in bench"
            :key="p.id"
            type="button"
            class="pick-option"
            :data-testid="`bench-${p.id}`"
            @click="bringOn(p.id)"
          >
            {{ tag(p.id) }}
          </button>
          <p v-if="!bench.length" class="subs-hint">Nobody on the bench.</p>
        </div>

        <template v-if="swapCodes.length">
          <h4 class="picker-title">Or move {{ tag(here) }} to</h4>
          <div class="swap-grid">
            <button
              v-for="code in swapCodes"
              :key="code"
              type="button"
              :class="['pick-option swap', { empty: !(code in shown) }]"
              :data-testid="`swap-${code}`"
              @click="set(stageSwap(teamStaged, team.pitch, pickSlot, code))"
            >
              <strong>{{ code }}</strong>
              <span>{{ code in shown ? jersey(shown[code]) : 'empty' }}</span>
            </button>
          </div>
        </template>

        <button type="button" class="cancel-button" @click="pickSlot = null">
          Close
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
/**
 * Live substitutions and position changes (SB-2119), as the Android scorer's
 * sub mode does them (SubModeScreen.kt). Shows who is on the pitch now and
 * never rewrites the starting XI: tap a position, pick who comes on or where
 * its player moves to, repeat, Confirm. Confirm posts OnPitch.net per team —
 * the subs first, then the moves that put everyone where they ended up.
 *
 * After a sub is picked the player who made way can be kept on in another
 * position, and then that position's player goes off instead (SB-2201).
 *
 * In `switch` mode (SB-2208) nobody comes on or goes off: tap two players
 * and they trade positions.
 */
import { ref, computed } from 'vue';
import {
  current,
  keepOn,
  net,
  replay,
  stageSub,
  stageSwap,
  stagedSubFor,
  unstageSub,
} from '@/utils/onPitch';

const props = defineProps({
  // 'subs', or 'switch' to only trade positions.
  mode: {
    type: String,
    default: 'subs',
  },
  // [{ id, name, order, pitch, vacated, roster, sentOff }]: `pitch` is the
  // current XI (position code -> player id), null with no lineup saved;
  // `vacated` the slots a sending-off emptied; `order` the formation's
  // position codes, for display.
  teams: {
    type: Array,
    required: true,
  },
  initialTeamId: {
    type: Number,
    default: null,
  },
  loading: {
    type: Boolean,
    default: false,
  },
  loadError: {
    type: String,
    default: null,
  },
  postSubstitution: {
    type: Function,
    default: null,
  },
  postPositionChange: {
    type: Function,
    default: null,
  },
});

const emit = defineEmits(['close', 'done']);

const teamId = ref(
  props.initialTeamId ??
    props.teams.find(t => t.pitch)?.id ??
    props.teams[0]?.id ??
    null
);
// Staged changes per team, in the order they were made.
const stagedByTeam = ref({});
// What each team's staging was before each change, for Undo.
const historyByTeam = ref({});
const pickSlot = ref(null);
// The staged substitute whose "goes off, or stays on at" question is open.
const askAbout = ref(null);
// Switch mode: the slot tapped first.
const firstPick = ref(null);
const switching = computed(() => props.mode === 'switch');
const saving = ref(false);
const error = ref('');

const team = computed(
  () => props.teams.find(t => t.id === teamId.value) || props.teams[0] || null
);
const teamStaged = computed(() => stagedByTeam.value[team.value?.id] || []);

// What Confirm will post, per team: swapping and swapping back nets to nothing.
const netFor = t =>
  t.pitch ? net(t.pitch, stagedByTeam.value[t.id] || []) : [];
const teamNet = computed(() => (team.value ? netFor(team.value) : []));
const pending = computed(() =>
  props.teams.reduce((n, t) => n + netFor(t).length, 0)
);

const shown = computed(() =>
  team.value?.pitch ? current(team.value.pitch, teamStaged.value) : {}
);
// Slots a sending-off emptied, following any staged move into one: the gap
// goes to where that player came from (SB-2201).
const gaps = computed(() =>
  team.value?.pitch
    ? replay(team.value.pitch, teamStaged.value, team.value.vacated || {})
        .vacated
    : {}
);
const vacatedCodes = computed(() =>
  Object.keys(gaps.value).filter(c => shown.value[c] === undefined)
);

// Every slot to draw, sent-off ones included, in formation order.
const slotCodes = computed(() => {
  const codes = [...Object.keys(shown.value), ...vacatedCodes.value];
  const order = team.value?.order || [];
  const rank = c => (order.includes(c) ? order.indexOf(c) : order.length);
  return codes
    .map((c, i) => ({ c, i }))
    .sort((a, b) => rank(a.c) - rank(b.c) || a.i - b.i)
    .map(x => x.c);
});

// Who each slot's player replaced (staged sub), and where they moved from.
const marks = computed(() => {
  const pitch = team.value?.pitch;
  const cameOnFor = {};
  const movedFrom = {};
  if (!pitch) return { cameOnFor, movedFrom, changed: new Set() };
  const subsOnly = teamStaged.value.filter(c => c.kind === 'sub');
  const before = new Map(
    Object.entries(current(pitch, subsOnly)).map(([pos, id]) => [id, pos])
  );
  for (const [pos, id] of Object.entries(shown.value)) {
    const sub = stagedSubFor(teamStaged.value, id);
    if (sub) cameOnFor[pos] = sub.outId;
    const from = before.get(id);
    if (from && from !== pos) movedFrom[pos] = from;
  }
  const changed = new Set([
    ...Object.keys(cameOnFor),
    ...Object.keys(movedFrom),
  ]);
  return { cameOnFor, movedFrom, changed };
});

const here = computed(() =>
  pickSlot.value ? shown.value[pickSlot.value] : undefined
);
const pickedSub = computed(() =>
  here.value !== undefined ? stagedSubFor(teamStaged.value, here.value) : null
);
// Not on the pitch, and not sent off (SB-2117).
const bench = computed(() => {
  const on = new Set(Object.values(shown.value));
  const gone = team.value?.sentOff || new Set();
  return (team.value?.roster || []).filter(
    p => !on.has(p.id) && !gone.has(p.id)
  );
});
// Where the tapped player can move: a teammate's slot (they swap), or one a
// sending-off emptied — someone has to go in goal.
const swapCodes = computed(() =>
  slotCodes.value.filter(c => c !== pickSlot.value)
);

// The open question: who came on where, who made way, and where he could stay
// on. Empty slots are not offered: nobody would go off, and the team would be
// a player up.
const displaced = computed(() => {
  const sub =
    askAbout.value === null
      ? null
      : stagedSubFor(teamStaged.value, askAbout.value);
  if (!sub) return null;
  const at = Object.keys(shown.value).find(c => shown.value[c] === sub.inId);
  if (!at || Object.values(shown.value).includes(sub.outId)) return null;
  return {
    ...sub,
    at,
    codes: slotCodes.value.filter(
      c => c !== at && shown.value[c] !== undefined
    ),
  };
});

const byId = computed(
  () => new Map((team.value?.roster || []).map(p => [p.id, p]))
);

function tag(id) {
  const p = byId.value.get(id);
  if (!p) return '?';
  const name = p.display_name;
  const number = p.jersey_number != null ? `#${p.jersey_number}` : null;
  if (!name || name === number || name === String(p.jersey_number)) {
    return number || '?';
  }
  return [number, name].filter(Boolean).join(' ');
}

function jersey(id) {
  const p = byId.value.get(id);
  if (!p) return '?';
  return p.jersey_number != null ? `#${p.jersey_number}` : p.display_name;
}

function describe(change) {
  if (change.kind === 'sub') {
    return `${tag(change.inId)} ON for ${tag(change.outId)}`;
  }
  return `${tag(change.playerId)} → ${change.position}`;
}

function setStaged(next) {
  const id = team.value.id;
  historyByTeam.value = {
    ...historyByTeam.value,
    [id]: [...(historyByTeam.value[id] || []), teamStaged.value],
  };
  stagedByTeam.value = { ...stagedByTeam.value, [id]: next };
  error.value = '';
}

function undoLast() {
  const id = team.value.id;
  const history = historyByTeam.value[id] || [];
  if (!history.length) return;
  firstPick.value = null;
  stagedByTeam.value = {
    ...stagedByTeam.value,
    [id]: history[history.length - 1],
  };
  historyByTeam.value = { ...historyByTeam.value, [id]: history.slice(0, -1) };
  error.value = '';
}

// Two taps trade positions; tapping the same slot again lets go of it. The
// second may be a slot a sending-off emptied, the first never is.
function switchSlot(code) {
  const first = firstPick.value;
  if (first === null) {
    firstPick.value = code;
    return;
  }
  firstPick.value = null;
  if (first !== code) {
    setStaged(stageSwap(teamStaged.value, team.value.pitch, first, code));
  }
}

function openSlot(code) {
  pickSlot.value = code;
  if (pickedSub.value) askAbout.value = pickedSub.value.inId;
}

function bringOn(inId) {
  set(stageSub(teamStaged.value, team.value.pitch, pickSlot.value, inId));
  askAbout.value = inId;
}

function set(next) {
  setStaged(next);
  pickSlot.value = null;
}

function selectTeam(id) {
  teamId.value = id;
  pickSlot.value = null;
  askAbout.value = null;
  firstPick.value = null;
}

function cancel() {
  if (saving.value) return;
  emit('close');
}

// Post in replay order — per team, subs then moves — and stop at the first
// refusal. Its message (a sent-off player is a 409) goes to the scorer. Once
// anything has been recorded the pitch has moved under the staged changes,
// so they are dropped rather than replayed against the wrong XI.
async function confirm() {
  if (!props.postSubstitution || !props.postPositionChange) return;
  saving.value = true;
  error.value = '';
  let recorded = 0;
  try {
    for (const t of props.teams) {
      for (const change of netFor(t)) {
        const result =
          change.kind === 'sub'
            ? await props.postSubstitution(t.id, change.outId, change.inId)
            : await props.postPositionChange(
                t.id,
                change.playerId,
                change.position
              );
        if (!result?.success) {
          error.value = result?.error || 'Could not record the change.';
          if (recorded > 0) {
            stagedByTeam.value = {};
            historyByTeam.value = {};
            error.value += ` ${recorded} change${recorded === 1 ? ' was' : 's were'} recorded before it — check the pitch.`;
          }
          return;
        }
        recorded += 1;
      }
    }
    emit('done', recorded);
  } finally {
    saving.value = false;
  }
}
</script>

<style scoped>
.subs-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.8);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: var(--z-overlay);
}

.subs-overlay.picker {
  z-index: var(--z-overlay-top);
}

.subs-sheet {
  background: #1e1e3f;
  color: white;
  width: 100%;
  max-width: 480px;
  max-height: 92vh;
  overflow-y: auto;
  border-radius: 12px 12px 0 0;
  padding: 16px;
}

@media (min-width: 640px) {
  .subs-overlay {
    align-items: center;
  }

  .subs-sheet {
    border-radius: 12px;
  }
}

.subs-title {
  font-size: 20px;
  font-weight: bold;
  text-align: center;
  margin-bottom: 12px;
}

.team-tabs {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}

.tab-button {
  flex: 1;
  min-height: 44px;
  padding: 8px 12px;
  border: 2px solid #444;
  border-radius: 8px;
  background: transparent;
  color: white;
  font-size: 14px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tab-button.active {
  border-color: #2196f3;
  background: rgba(33, 150, 243, 0.2);
}

.subs-hint {
  color: #aaa;
  font-size: 13px;
  margin-bottom: 8px;
}

.no-lineup {
  text-align: center;
  padding: 24px 0;
  font-size: 15px;
}

.short-handed {
  color: #f87171;
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 8px;
}

.slot-list,
.staged-list {
  list-style: none;
  padding: 0;
  margin: 0;
}

.slot-list li + li {
  margin-top: 6px;
}

/* Switching takes two taps: the whole pitch fits without a scroll. */
.slot-list.two-up {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}

.slot-list.two-up li {
  min-width: 0;
}

.slot-list.two-up li + li {
  margin-top: 0;
}

.slot-list.two-up .slot {
  flex-wrap: wrap;
  gap: 0 8px;
  padding: 6px 10px;
}

.slot-list.two-up .slot-code {
  width: 40px;
}

.slot-list.two-up .slot-mark {
  flex-basis: 100%;
}

.switch-hint {
  color: white;
  font-size: 15px;
}

.slot {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-height: 52px;
  padding: 0 12px;
  border-radius: 8px;
  border: none;
  background: #16213e;
  color: white;
  font-size: 15px;
  text-align: left;
}

button.slot {
  cursor: pointer;
}

.slot.changed {
  background: rgba(33, 150, 243, 0.25);
  border: 2px solid #2196f3;
}

.slot.picked {
  background: #ffc107;
  color: black;
}

.slot.sent-off {
  background: rgba(198, 40, 40, 0.3);
  border: 2px solid #c62828;
}

.slot-code {
  width: 48px;
  font-weight: bold;
}

.slot-player {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.slot-mark {
  font-size: 12px;
  color: #ccc;
  white-space: nowrap;
}

.staged-list {
  margin-top: 12px;
  font-size: 15px;
}

.staged-list li {
  padding: 4px 0;
}

.undo-button {
  margin-top: 8px;
  min-height: 44px;
  padding: 8px 16px;
  border: 2px solid #444;
  border-radius: 8px;
  background: transparent;
  color: #ffc107;
  font-size: 14px;
}

.subs-error {
  margin-top: 12px;
  padding: 8px 12px;
  border-radius: 6px;
  background: #fef2f2;
  color: #991b1b;
  font-size: 14px;
  font-weight: 600;
}

/* Pinned, so the question and Confirm never need a scroll. */
.subs-footer {
  position: sticky;
  bottom: -16px;
  margin: 12px -16px -16px;
  padding: 12px 16px 16px;
  background: #1e1e3f;
  border-top: 1px solid #444;
}

.stays-on {
  margin-bottom: 12px;
}

.stays-on-title {
  margin-bottom: 8px;
  font-size: 14px;
}

.stays-on-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 6px;
}

.stays-on-grid .pick-option {
  min-height: 48px;
  padding: 4px;
}

.subs-actions {
  display: flex;
  gap: 12px;
}

.cancel-button,
.submit-button {
  flex: 1;
  min-height: 48px;
  padding: 12px;
  border: none;
  border-radius: 8px;
  font-size: 16px;
  font-weight: 600;
  color: white;
}

.cancel-button {
  background: #444;
  width: 100%;
  margin-top: 12px;
}

.subs-actions .cancel-button {
  margin-top: 0;
}

.submit-button {
  background: #4caf50;
}

.submit-button:disabled {
  background: #666;
}

.picker-title {
  font-size: 16px;
  font-weight: 600;
  margin: 8px 0;
}

.bench-grid,
.swap-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.swap-grid {
  grid-template-columns: repeat(4, 1fr);
}

.pick-option {
  min-height: 48px;
  padding: 8px;
  border: 2px solid #444;
  border-radius: 8px;
  background: transparent;
  color: white;
  font-size: 14px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pick-option.swap {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-height: 56px;
}

.pick-option.empty {
  border-color: #c62828;
}

.pick-option.undo {
  width: 100%;
  margin-bottom: 8px;
  border-color: #ffc107;
  color: #ffc107;
}
</style>
