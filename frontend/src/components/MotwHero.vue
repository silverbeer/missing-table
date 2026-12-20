<template>
  <!--
    Match of the Week (SB-1010).

    Deliberately a strip and not a billboard. It is never the thing the person
    came to this tab for: it sits above Week Navigation as one line and only
    opens when asked. Since SB-1639 it shows the pick for the age group (and
    pool) the Matches filters are on.

    Closed, it withholds the fixture on purpose: one pick a week is small
    enough to be worth revealing rather than announcing. The cost is real (a
    visitor who never clicks never learns who was picked), which is why the
    teaser still says there IS a pick, and why the picked row downstairs
    carries its own amber bar.
  -->
  <FeaturedStrip
    v-model:open="expanded"
    name="motw"
    data-testid="motw-hero"
    :data-state="state"
  >
    <template #title>Match of the Week</template>
    <template #summary>
      <!-- There is one pick per age group, so the strip says whose it is
           before anyone opens it. -->
      <AgeTag v-if="ageGroupLabel" data-testid="motw-age">{{
        ageGroupLabel
      }}</AgeTag>
      <span
        class="min-w-0 flex-1 text-[13px] text-fg-muted group-hover:text-fg"
        >{{ TEASERS[state] }}</span
      >
    </template>

    <div class="flex flex-col gap-2.5 px-5 pb-4.5 pt-1">
      <span
        :class="[
          'self-start rounded-full border px-2.5 py-1 text-xs font-semibold',
          state === 'live'
            ? 'border-danger-solid bg-danger-solid text-white'
            : 'border-line bg-surface-alt text-fg-muted',
        ]"
        :data-state="state"
        data-testid="motw-status"
      >
        {{ statusLabel }}
      </span>

      <!-- Sides size to their content and sit next to the middle, rather than
           pushing the names to opposite edges. On a phone they stack. -->
      <div
        class="flex flex-wrap items-center gap-5 max-sm:flex-col max-sm:items-start max-sm:gap-2.5"
      >
        <div class="flex min-w-0 items-center gap-3">
          <ClubLogo
            :logo-url="match.home_team_club?.logo_url"
            :name="match.home_team_name"
            size="lg"
          />
          <span :class="teamClass('away')" data-testid="motw-home">{{
            match.home_team_name
          }}</span>
        </div>

        <div class="shrink-0 px-1">
          <!-- A scheduled match never renders 0–0: that is a result nobody
               recorded (CLAUDE.md rule 2). -->
          <span
            v-if="hasScore"
            class="text-[26px] font-extrabold tracking-tight text-fg tabular-nums"
            data-testid="motw-score"
          >
            {{ match.home_score }}<span class="px-1.5 text-fg-muted">–</span
            >{{ match.away_score }}
          </span>
          <span
            v-else
            class="text-[13px] font-semibold uppercase tracking-wider text-fg-muted"
            data-testid="motw-vs"
            >vs</span
          >
        </div>

        <div
          class="flex min-w-0 items-center gap-3 max-sm:flex-row-reverse max-sm:justify-start"
        >
          <span :class="teamClass('home')" data-testid="motw-away">{{
            match.away_team_name
          }}</span>
          <ClubLogo
            :logo-url="match.away_team_club?.logo_url"
            :name="match.away_team_name"
            size="lg"
          />
        </div>
      </div>

      <p
        v-if="resultLine"
        class="text-[15px] font-bold text-fg"
        data-testid="motw-result"
      >
        {{ resultLine }}
      </p>

      <p class="text-[13px] text-fg-muted" data-testid="motw-meta">
        {{ metaLine }}
      </p>

      <!--
        The line that makes the case, and what fills the "Why it's the match
        of the week" panel on the share card: no line, no panel. Absent
        renders as absent for everyone; admins also get the way to write one,
        right here, because that is the moment they want to.
      -->
      <MotwBlurbEditor
        v-if="editing"
        :blurb="blurb"
        :saving="saving"
        @save="$emit('save-blurb', $event)"
        @cancel="editing = false"
      />
      <p
        v-else-if="blurb"
        class="max-w-[62ch] text-[15px] leading-[22px] text-fg"
        data-testid="motw-blurb"
      >
        {{ blurb }}
        <AppButton
          v-if="canEdit"
          variant="quiet"
          data-testid="motw-blurb-edit"
          @click="editing = true"
          >Edit</AppButton
        >
      </p>
      <AppButton
        v-else-if="canEdit"
        class="self-start"
        data-testid="motw-blurb-add"
        @click="editing = true"
        >+ Add a line about this match</AppButton
      >

      <!-- "Why this is the Match of the Week" (SB-1552, SB-1577). Admins edit
           it in place; everyone else sees the list or nothing. -->
      <MotwReasonsEditor
        v-if="editingReasons"
        :reasons="reasons"
        :saving="saving"
        @save="$emit('save-reasons', $event)"
        @cancel="editingReasons = false"
      />
      <template v-else>
        <MotwReasons :reasons="reasons" />
        <AppButton
          v-if="canEdit"
          class="self-start"
          data-testid="motw-reasons-edit"
          @click="editingReasons = true"
          >{{
            hasReasons(reasons) ? 'Edit reasons' : '+ Add reasons'
          }}</AppButton
        >
      </template>

      <div class="flex flex-wrap gap-2.5 pt-1">
        <AppButton
          variant="primary"
          data-testid="motw-preview"
          @click="$emit('preview', match)"
          >{{ hasScore ? 'View match' : 'Preview' }}</AppButton
        >
        <AppButton
          v-if="canShare"
          data-testid="motw-share"
          @click="$emit('share', match)"
          >Share to Instagram</AppButton
        >
      </div>
    </div>
  </FeaturedStrip>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import AgeTag from '@/components/featured/AgeTag.vue';
import FeaturedStrip from '@/components/featured/FeaturedStrip.vue';
import MotwBlurbEditor from '@/components/featured/MotwBlurbEditor.vue';
import MotwReasons from '@/components/MotwReasons.vue';
import MotwReasonsEditor from '@/components/MotwReasonsEditor.vue';
import AppButton from '@/components/ui/AppButton.vue';
import { hasReasons } from '@/utils/featuredReasons';
import {
  featuredHasScore,
  featuredMetaLine,
  featuredResultLine,
  featuredState,
  featuredStatusLabel,
  featuredWinner,
} from '@/utils/featuredMatch';

const props = defineProps({
  match: { type: Object, required: true },
  blurb: { type: String, default: null },
  // [{text, kind}] or null. null = never provided, [] = provided empty.
  reasons: { type: Array, default: null },
  // Generating a share card is open to anyone signed in (SB-659), so the
  // button is hidden rather than shown-and-failing for logged-out viewers.
  canShare: { type: Boolean, default: false },
  // Admins can write the editorial line. Everyone else sees it read-only.
  canEdit: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
});
defineEmits(['preview', 'share', 'save-blurb', 'save-reasons']);

// Enough to be worth a click (there is a pick, and roughly when it is)
// without giving the fixture away.
const TEASERS = {
  live: 'Being played right now — reveal',
  final: 'Played — reveal the result',
  upcoming: 'Reveal this week’s pick',
};

const expanded = ref(false);
const editing = ref(false);
const editingReasons = ref(false);

// The parent owns the save. When it lands, the new text arrives as a prop and
// the editor closes; a failed save leaves it open with the text still there.
watch(
  () => props.blurb,
  () => {
    if (!props.saving) editing.value = false;
  }
);
watch(
  () => props.reasons,
  () => {
    if (!props.saving) editingReasons.value = false;
  }
);

const ageGroupLabel = computed(() => {
  const name = props.match.age_group_name;
  return name && name !== 'Unknown' ? name : null;
});
const state = computed(() => featuredState(props.match.match_status));
const hasScore = computed(() => featuredHasScore(props.match));
const winner = computed(() => featuredWinner(props.match));
const resultLine = computed(() => featuredResultLine(props.match));
const statusLabel = computed(() => featuredStatusLabel(props.match));
const metaLine = computed(() => featuredMetaLine(props.match));

// The beaten side is dimmed rather than the winner being coloured: one change
// of weight reads as a result, two competing highlights as decoration.
const teamClass = beatenBy => [
  'wrap-anywhere text-[19px] tracking-tight max-sm:text-lg',
  winner.value === beatenBy
    ? 'font-semibold text-fg-muted'
    : 'font-bold text-fg',
];
</script>
