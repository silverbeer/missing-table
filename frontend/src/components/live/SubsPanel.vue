<template>
  <ModalOverlay
    :label="title"
    align="end"
    max-width="max-w-[480px]"
    @close="cancel"
  >
    <div class="space-y-3 p-4 text-fg" data-testid="subs-panel">
      <h3 class="text-center text-xl font-bold">{{ title }}</h3>

      <TeamPicker
        :model-value="team?.id"
        :teams="teams"
        @update:model-value="selectTeam"
      >
        <template #default="{ team: t }">
          {{ t.name
          }}<template v-if="netFor(t).length">
            ({{ netFor(t).length }})</template
          >
        </template>
      </TeamPicker>

      <EmptyState v-if="loading" role="status">Loading lineups…</EmptyState>
      <AppNotice v-else-if="loadError">{{ loadError }}</AppNotice>
      <EmptyState v-else-if="team && !team.pitch">
        No lineup saved for {{ team.name }}. Set the starting XI in Lineup first
        — {{ switching ? 'positions' : 'subs' }} are tracked against it.
      </EmptyState>

      <template v-else-if="team">
        <p
          v-if="switching"
          class="font-semibold"
          data-testid="switch-hint"
          aria-live="polite"
        >
          <template v-if="firstPick"
            >{{ tag(shown[firstPick]) }} ({{ firstPick }}) — now tap who to
            switch with.</template
          >
          <template v-else>Tap two players to switch them.</template>
        </p>
        <p v-else class="text-sm text-fg-muted">
          Tap a player to sub them off or move them to another position.
        </p>
        <!-- A sending-off (SB-2117): the team plays short, and says so. -->
        <p
          v-if="vacatedCodes.length"
          class="text-sm font-bold text-danger"
          data-testid="short-handed"
        >
          {{ Object.keys(shown).length }} on the pitch — sent off:
          {{ vacatedCodes.map(c => tag(gaps[c])).join(', ') }}
        </p>

        <!-- Switching takes two taps: two columns, so the whole pitch fits
             without a scroll. -->
        <ul :class="['grid gap-1.5', switching && 'grid-cols-2']">
          <li v-for="code in slotCodes" :key="code" class="min-w-0">
            <component
              :is="tappable(code) ? 'button' : 'div'"
              :type="tappable(code) ? 'button' : undefined"
              :class="[
                'flex min-h-[52px] w-full items-center rounded-lg border-2 text-left text-[15px]',
                switching ? 'flex-wrap gap-x-2 px-2.5 py-1.5' : 'gap-3 px-3',
                SLOT_LOOKS[slotState(code)],
              ]"
              :data-state="slotState(code)"
              :data-testid="`slot-${code}`"
              :aria-pressed="
                switching && tappable(code) ? firstPick === code : undefined
              "
              @click="tapSlot(code)"
            >
              <span :class="['font-bold', switching ? 'w-10' : 'w-12']">{{
                code
              }}</span>
              <span class="min-w-0 flex-1 truncate">{{
                shown[code] !== undefined
                  ? tag(shown[code])
                  : tappable(code)
                    ? 'empty'
                    : 'Sent off'
              }}</span>
              <span
                v-for="mark in marksOf(code)"
                :key="mark"
                :class="[
                  'whitespace-nowrap text-xs opacity-80',
                  switching && 'basis-full',
                ]"
                >{{ mark }}</span
              >
            </component>
          </li>
        </ul>

        <ul v-if="teamNet.length" class="space-y-1" data-testid="staged">
          <li v-for="(change, i) in teamNet" :key="i">
            {{ describe(change) }}
          </li>
        </ul>
        <AppButton
          v-if="(historyByTeam[team.id] || []).length"
          data-testid="undo-last"
          @click="undoLast"
          >Undo last</AppButton
        >
      </template>

      <AppNotice v-if="error" data-testid="subs-error">{{ error }}</AppNotice>

      <!-- Pinned, so the question and Confirm never need a scroll. -->
      <div
        class="sticky bottom-0 -mx-4 -mb-4 space-y-3 rounded-b-lg border-t border-line bg-card p-4"
      >
        <!-- The sub is already staged; this only matters when the player who
             made way stays on somewhere else (SB-2201). -->
        <div v-if="displaced" data-testid="stays-on">
          <p class="mb-2 text-sm">
            {{ tag(displaced.inId) }} on at {{ displaced.at }}.
            <strong>{{ tag(displaced.outId) }} goes off</strong>, or stays on
            at:
          </p>
          <div class="grid grid-cols-5 gap-1.5">
            <PositionButton
              v-for="code in displaced.codes"
              :key="code"
              :code="code"
              :detail="jersey(shown[code])"
              :data-testid="`stay-${code}`"
              :aria-label="`${tag(displaced.outId)} stays on at ${code}, ${tag(shown[code])} goes off`"
              @click="
                setStaged(keepOn(teamStaged, team.pitch, displaced.inId, code))
              "
            />
          </div>
        </div>

        <div class="flex gap-3">
          <AppButton
            class="min-h-[48px]! flex-1"
            :disabled="saving"
            @click="cancel"
            >Cancel</AppButton
          >
          <AppButton
            variant="primary"
            class="min-h-[48px]! flex-1"
            data-testid="confirm-subs"
            :disabled="pending === 0 || saving"
            @click="confirm"
            >{{
              saving
                ? 'Saving...'
                : pending
                  ? `Confirm (${pending})`
                  : 'Confirm'
            }}</AppButton
          >
        </div>
      </div>
    </div>
  </ModalOverlay>

  <!-- Who comes on, or who to swap with, for the tapped slot -->
  <AppDialog
    v-if="pickSlot && here !== undefined"
    :title="`ON for ${tag(pickedSub ? pickedSub.outId : here)} (${pickSlot})`"
    data-testid="slot-picker"
    @close="pickSlot = null"
  >
    <AppButton
      v-if="pickedSub"
      class="w-full"
      data-testid="unstage-sub"
      @click="set(unstageSub(teamStaged, team.pitch, pickSlot))"
      >Undo — keep {{ tag(pickedSub.outId) }}</AppButton
    >
    <div v-if="bench.length" class="grid grid-cols-2 gap-2">
      <AppButton
        v-for="p in bench"
        :key="p.id"
        class="min-h-[48px]! min-w-0"
        :data-testid="`bench-${p.id}`"
        @click="bringOn(p.id)"
      >
        <span class="truncate">{{ tag(p.id) }}</span>
      </AppButton>
    </div>
    <p v-else class="text-sm text-fg-muted">Nobody on the bench.</p>

    <template v-if="swapCodes.length">
      <h4 class="font-semibold">Or move {{ tag(here) }} to</h4>
      <div class="grid grid-cols-4 gap-2">
        <PositionButton
          v-for="code in swapCodes"
          :key="code"
          :code="code"
          :detail="code in shown ? jersey(shown[code]) : 'empty'"
          :empty="!(code in shown)"
          :data-testid="`swap-${code}`"
          @click="set(stageSwap(teamStaged, team.pitch, pickSlot, code))"
        />
      </div>
    </template>
    <template #footer>
      <AppButton @click="pickSlot = null">Close</AppButton>
    </template>
  </AppDialog>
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
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import ModalOverlay from '@/components/ui/ModalOverlay.vue';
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
import { playerLabel } from '@/utils/playerLabel';
import PositionButton from './PositionButton.vue';
import TeamPicker from './TeamPicker.vue';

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
const title = computed(() => (switching.value ? 'Switch positions' : 'Subs'));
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

const tag = id => playerLabel(byId.value.get(id)) || '?';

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

// How a slot looks: what happened to it, or that it was tapped first.
const SLOT_LOOKS = {
  plain: 'border-transparent bg-surface-alt',
  changed: 'border-brand-400 bg-brand-400/15',
  picked: 'border-fg bg-fg text-card',
  'sent-off': 'border-danger bg-danger/10',
};
function slotState(code) {
  if (firstPick.value === code) return 'picked';
  if (shown.value[code] === undefined) return 'sent-off';
  return marks.value.changed.has(code) ? 'changed' : 'plain';
}
// A gap a sending-off left takes a player, but has none to give.
const tappable = code =>
  shown.value[code] !== undefined || firstPick.value !== null;

function marksOf(code) {
  if (!tappable(code)) return [tag(gaps.value[code])];
  const { cameOnFor, movedFrom } = marks.value;
  return [
    cameOnFor[code] !== undefined && `off ${tag(cameOnFor[code])}`,
    movedFrom[code] && `from ${movedFrom[code]}`,
  ].filter(Boolean);
}

function tapSlot(code) {
  if (!tappable(code)) return;
  if (switching.value) switchSlot(code);
  else openSlot(code);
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
