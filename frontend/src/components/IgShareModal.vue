<template>
  <!-- SB-32: Instagram share modal. Draws <IgShareCard> at full size
       (1080×1080, or 1080×1920 for the Fest Story, SB-1883) and turns it into
       a PNG; the source photo goes to R2 so it stays with the match. In render
       mode (SB-2006) there is only the card, for a headless browser. -->
  <div
    v-if="open"
    class="contents"
    :class="{ 'ig-render': !!renderTemplate }"
    data-testid="ig-share-modal"
  >
    <AppDialog
      v-if="!renderTemplate"
      title="Share to Instagram"
      max-width="max-w-[560px]"
      @close="onClose"
    >
      <!-- Only a finished match has both. -->
      <AppSegmented
        v-if="isCompleted && !isTeamCardTemplate"
        v-model="mode"
        label="Before or after the match"
        :options="MODES"
      />

      <div
        class="grid grid-cols-2 gap-2 sm:grid-cols-3"
        role="group"
        aria-label="Card template"
        data-testid="ig-template-picker"
      >
        <AppChip
          v-for="opt in availableTemplates"
          :key="opt.value"
          block
          :selected="template === opt.value"
          :data-testid="`ig-template-${opt.value}`"
          @click="chooseTemplate(opt.value)"
        >
          <span class="font-bold">{{ opt.label }}</span>
          <span class="text-xs opacity-80">{{ opt.sub }}</span>
        </AppChip>
      </div>

      <!-- SB-1917: which team's Fest schedule the card shows. -->
      <div v-if="isTeamCardTemplate" data-testid="ig-schedule-team-picker">
        <p class="mb-1 text-sm font-semibold">Team</p>
        <div role="group" aria-label="Team" class="flex flex-wrap gap-2">
          <AppChip
            v-for="opt in scheduleTeamOptions"
            :key="opt.value"
            :selected="scheduleSide === opt.value"
            :data-testid="`ig-schedule-team-${opt.value}`"
            @click="scheduleSide = opt.value"
          >
            {{ opt.label }}
          </AppChip>
        </div>
      </div>

      <!-- SB-659: opens on the viewer's own club when they are on one of these
           teams, since that is almost always the feed the card is going to.
           The Fest cards keep the Fest palette: no team colors to pick. -->
      <div v-if="!isFestTemplate" data-testid="ig-accent-picker">
        <p class="mb-1 text-sm font-semibold">Card colors</p>
        <div role="group" aria-label="Card colors" class="flex flex-wrap gap-2">
          <AppChip
            v-for="opt in accentOptions"
            :key="opt.value"
            class="inline-flex max-w-full items-center gap-2"
            :selected="accentPreference === opt.value"
            :disabled="opt.disabled"
            :title="opt.reason || `Use ${opt.label} colors`"
            :data-testid="`ig-accent-${opt.value}`"
            @click="accentPreference = opt.value"
          >
            <!-- The ring keeps a dark or absent swatch visible. -->
            <span
              class="h-4 w-4 shrink-0 rounded-sm ring-1 ring-inset ring-fg-muted/60"
              :style="{ background: opt.color || 'transparent' }"
            ></span>
            <span class="truncate">{{ opt.label }}</span>
          </AppChip>
        </div>
        <p
          v-if="unavailableAccentReason"
          class="mt-1 text-xs text-fg-muted"
          data-testid="ig-accent-note"
        >
          {{ unavailableAccentReason }}
        </p>
      </div>

      <div
        v-if="!isTeamCardTemplate"
        class="flex flex-wrap items-center gap-3"
        data-testid="ig-file-picker"
      >
        <AppButton @click="fileInput.click()">
          {{ photoFile ? 'Replace photo' : 'Choose photo' }}
        </AppButton>
        <input
          ref="fileInput"
          type="file"
          accept="image/jpeg,image/png"
          class="hidden"
          aria-label="Photo"
          data-testid="ig-file-input"
          @change="onFileChange"
        />
        <span
          v-if="photoFile"
          class="text-xs text-fg-muted"
          data-testid="ig-file-meta"
        >
          {{ photoFile.name }} ({{ formatBytes(photoFile.size) }})
        </span>
      </div>

      <p
        v-if="needsPhotoHint"
        class="text-sm text-fg-muted"
        data-testid="ig-photo-hint"
      >
        Fest Photo is built around your photo — add one from the match.
      </p>
      <AppNotice v-if="fileError" data-testid="ig-file-error">
        {{ fileError }}
      </AppNotice>

      <p
        v-if="captureBlocked"
        class="text-sm text-fg-muted"
        data-testid="ig-schedule-status"
      >
        {{ teamCardError || 'Loading…' }}
      </p>
      <CardPreview
        v-else
        :height="cardSize.height"
        :max-width="PREVIEW_WIDTHS[cardSize.shape]"
      >
        <IgShareCard v-bind="card" data-testid="ig-preview-card" />
      </CardPreview>

      <AppNotice v-if="imageError" data-testid="ig-upload-error">
        {{ imageError }}
      </AppNotice>

      <CardImageButtons
        id="ig"
        :copy-text="copyText"
        :save-text="saveText"
        :disabled="busy || captureBlocked"
        @copy="copy"
        @save="save"
      />

      <!-- SB-2106: any card, as drawn here, to the Story (admins). -->
      <InstagramStoryPost
        :match-id="match.id"
        :template="template"
        :capture="draw"
        :disabled="busy || captureBlocked"
      />

      <p class="text-xs text-fg-muted" data-testid="ig-hint">
        {{ HINTS[cardSize.shape] }}
      </p>
    </AppDialog>

    <!-- The full-size card the PNG is drawn from. In the page so its styles
         compute, offscreen so it takes no room. -->
    <div
      class="ig-capture-host"
      :style="{ height: `${cardSize.height}px` }"
      aria-hidden="true"
    >
      <IgShareCard
        v-if="!captureBlocked"
        ref="captureCard"
        v-bind="card"
        data-testid="ig-capture-card"
      />
    </div>
  </div>
</template>

<script setup>
import { computed, ref, toRef, watch } from 'vue';
import IgShareCard from './IgShareCard.vue';
import InstagramStoryPost from './InstagramStoryPost.vue';
import CardImageButtons from './ig/CardImageButtons.vue';
import CardPreview from './ig/CardPreview.vue';
import AppButton from './ui/AppButton.vue';
import AppChip from './ui/AppChip.vue';
import AppDialog from './ui/AppDialog.vue';
import AppNotice from './ui/AppNotice.vue';
import AppSegmented from './ui/AppSegmented.vue';
import { useCardImage } from '@/composables/useCardImage';
import { isUsableAccent, MT_ACCENT } from '@/composables/useIgShareData';
import { useTeamCard } from '@/composables/useTeamCard';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import { isFestTournament } from '@/utils/festCard';
import { motdPickFor } from '@/utils/festMotd';
import { inlineSvgsAsImages } from '@/utils/igCapture';
import {
  cardSizeOf,
  FEST_TEMPLATES,
  SVG_TEMPLATES,
  TEAM_CARD_KIND,
  TEMPLATES,
} from '@/utils/igTemplates';

const MAX_PHOTO_BYTES = 5 * 1024 * 1024;
const ACCEPTED_TYPES = ['image/jpeg', 'image/png'];
const MODES = [
  {
    id: 'preview',
    label: 'Preview',
    attrs: { 'data-testid': 'ig-mode-preview' },
  },
  { id: 'result', label: 'Result', attrs: { 'data-testid': 'ig-mode-result' } },
];
// On screen; a Story is tall, so it gets less.
const PREVIEW_WIDTHS = { square: 520, portrait: 432, story: 324 };
const HINTS = {
  square:
    "The card is generated at 1080×1080 — Instagram's square size. Paste it into a new post.",
  portrait:
    "The card is generated at 1080×1350 — Instagram's portrait post size. Paste it into a new post.",
  story:
    'The card is generated at 1080×1920 — Instagram Story size. Add it to your Story.',
};

const formatBytes = bytes => {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
};

const props = defineProps({
  open: { type: Boolean, default: false },
  match: { type: Object, required: true },
  // Goal/card events for the match. Used to render scorers on the
  // result card when the match was live-scored (SB-33).
  events: { type: Array, default: () => [] },
  // SB-659: generating a card is open to anyone signed in, but writing
  // the photo onto the match is not. False hides the upload affordance
  // rather than letting it fail against the backend.
  canPersistPhoto: { type: Boolean, default: false },
  // The team the viewer belongs to, when it is one of the two playing.
  // Seeds the accent choice so a player gets their own club's colors
  // without touching the picker. Null for admins and neutrals.
  viewerTeamId: { type: Number, default: null },
  // The viewer's club, when it is one of the two playing. Covers club
  // fans and club managers, who have no team_id of their own.
  viewerClubId: { type: Number, default: null },
  // SB-1010: this match is the current Match of the Week. Unlocks the MOTW
  // template and makes it the opening choice, since someone who pressed
  // share on the MOTW strip wants the MOTW card.
  isMotw: { type: Boolean, default: false },
  blurb: { type: String, default: null },
  weekNumber: { type: Number, default: null },
  // SB-2006: render mode, for the headless card renderer behind
  // /render/card. The template, side and mode are given rather than
  // picked, and `render-state` reports when the card's data is in.
  renderTemplate: { type: String, default: null },
  renderSide: { type: String, default: 'home' },
  renderMode: { type: String, default: null },
  // SB-2097: the goal a live goal Story names, for the fest card.
  renderGoal: { type: Number, default: null },
});
const emit = defineEmits(['close', 'photo-uploaded', 'render-state']);

const authStore = useAuthStore();
const fileInput = ref(null);
const captureCard = ref(null);

const photoFile = ref(null);
const localPhotoUrl = ref(null);
const fileError = ref(null);
const uploadedKey = ref(null);

const isCompleted = computed(() => props.match?.match_status === 'completed');

const mode = ref('preview');
const template = ref('overlay');
// 'auto' | 'home' | 'away' | 'mt'
const accentPreference = ref('auto');

const hasTournamentRound = computed(() => !!props.match?.tournament_round);
const isFest = computed(() => isFestTournament(props.match));

const cardSize = computed(() => cardSizeOf(template.value));

// The cards about one team (SB-1917, SB-1918).
const teamCardKind = computed(() => TEAM_CARD_KIND[template.value] || null);
const isTeamCardTemplate = computed(() => !!teamCardKind.value);
const teamCard = useTeamCard({
  match: toRef(props, 'match'),
  open: toRef(props, 'open'),
  kind: teamCardKind,
});
const {
  side: scheduleSide,
  options: scheduleTeamOptions,
  card: teamCardData,
  error: teamCardError,
  schedule,
  path,
} = teamCard;
const captureBlocked = computed(
  () => isTeamCardTemplate.value && !teamCardData.value
);

// SB-1883: the Fest Story's stat panels. Fetched once per open; a
// failure leaves it null and the card renders without them.
const matchup = ref(null);
// SB-2006: whether the last load has answered, either way.
const matchupDone = ref(false);
let matchupRequest = 0;
const loadMatchup = async () => {
  const id = props.match?.id;
  const request = ++matchupRequest;
  matchup.value = null;
  matchupDone.value = false;
  if (!id) {
    matchupDone.value = true;
    return;
  }
  try {
    const data = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/matches/${id}/matchup`
    );
    if (request === matchupRequest) matchup.value = data || null;
  } catch {
    if (request === matchupRequest) matchup.value = null;
  } finally {
    if (request === matchupRequest) matchupDone.value = true;
  }
};

// SB-1930: this match's Match of the Day pick, when it is one. Looked up
// from the day's picks rather than passed in, so the card is offered
// wherever the share is opened from. A failure or no pick leaves it null
// and the card is simply not offered.
const motdPick = ref(null);
const motdDone = ref(false);
// Set once the visitor picks a template, so a pick that arrives late
// never swaps the card out from under them.
const templateChosen = ref(false);
let motdRequest = 0;
const loadMotd = async () => {
  const m = props.match;
  const request = ++motdRequest;
  motdPick.value = null;
  motdDone.value = false;
  const day = String(m?.match_date || '').slice(0, 10);
  if (!m?.id || !m.tournament_id || !day) {
    motdDone.value = true;
    return;
  }
  try {
    const q = new URLSearchParams({ date: day });
    const data = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/tournaments/${m.tournament_id}/motd?${q}`
    );
    if (request !== motdRequest) return;
    motdPick.value = motdPickFor(data?.picks, m.id);
    // The pick's own card wins, as the MOTW card does for its pick.
    if (motdPick.value && !templateChosen.value && template.value === 'fest')
      template.value = 'fest-motd';
  } catch {
    if (request === motdRequest) motdPick.value = null;
  } finally {
    if (request === motdRequest) motdDone.value = true;
  }
};
const chooseTemplate = value => {
  templateChosen.value = true;
  template.value = value;
};

// SB-659: accent options, with the unusable ones disabled and a reason
// attached. A club whose color is the seeded gray or too dark to see on
// the card cannot be offered — but saying so beats silently handing back
// a different color than the one that was clicked.
const accentOptions = computed(() => {
  const m = props.match || {};
  const side = (value, club, teamName) => {
    const color = club?.primary_color || null;
    const usable = isUsableAccent(color);
    return {
      value,
      label: teamName || (value === 'home' ? 'Home' : 'Away'),
      color: usable ? color : null,
      disabled: !usable,
      reason: !color
        ? 'No club color on file'
        : !usable
          ? 'Too dark or unset — would not be visible'
          : null,
    };
  };
  return [
    side('home', m.home_team_club, m.home_team_name),
    side('away', m.away_team_club, m.away_team_name),
    {
      value: 'mt',
      label: 'Missing Table',
      color: MT_ACCENT,
      disabled: false,
      reason: null,
    },
  ];
});

// One line explaining any greyed-out club, so a user whose own team is
// unavailable learns it is missing club data rather than a bug.
const unavailableAccentReason = computed(() => {
  const blocked = accentOptions.value.filter(o => o.disabled);
  if (!blocked.length) return null;
  return blocked.map(o => `${o.label}: ${o.reason.toLowerCase()}`).join(' · ');
});

// Which side, if any, the viewer belongs to. Team first — it is the
// more specific claim — then club, which is all a club fan or club
// manager has.
const viewerSide = computed(() => {
  const m = props.match;
  if (!m) return null;

  const teamId = props.viewerTeamId;
  if (teamId) {
    if (teamId === m.home_team_id) return 'home';
    if (teamId === m.away_team_id) return 'away';
  }

  const clubId = props.viewerClubId;
  if (clubId) {
    if (clubId === m.home_team_club?.id) return 'home';
    if (clubId === m.away_team_club?.id) return 'away';
  }
  return null;
});

// The MOTW card is only offered for the match that actually is the pick.
// A "Match of the Week" frame around an ordinary fixture would be a
// graphic claiming something untrue, which is worse than one fewer
// template.
//
// A Fest match gets only the Fest family (SB-1893): the generic cards
// were built for league weekends, not the Fest. MOTW stays when the
// match is the pick, for the reason above.
const availableTemplates = computed(() =>
  TEMPLATES.filter(t => {
    if (t.motwOnly) return props.isMotw;
    if (t.motdOnly) return isFest.value && !!motdPick.value;
    if (isFest.value) return !!t.festOnly;
    return !t.festOnly && (!t.tournamentOnly || hasTournamentRound.value);
  })
);
const isFestTemplate = computed(() => FEST_TEMPLATES.has(template.value));
// The chosen template is built around a photo the visitor has not added.
const needsPhotoHint = computed(
  () =>
    !photoFile.value &&
    !!TEMPLATES.find(t => t.value === template.value)?.wantsPhoto
);

const {
  busy,
  error: imageError,
  copyText,
  saveText,
  draw,
  copy,
  save,
  drop: dropHeldCard,
} = useCardImage({
  element: () => captureCard.value?.root,
  size: () => cardSize.value,
  background: () => '#0b0b0d',
  fonts: () => [
    '400 116px Anton',
    ...(isFestTemplate.value ? ['italic 900 74px "Barlow Condensed"'] : []),
  ],
  // The Fest mesas are inline SVG, which html2canvas leaves out of the PNG;
  // draw them as images instead (SB-1916).
  onclone: el =>
    SVG_TEMPLATES.has(template.value) ? inlineSvgsAsImages(el) : null,
  before: () => ensurePhotoUploaded(),
  fileName: () =>
    isTeamCardTemplate.value
      ? `${template.value}-${teamCard.teamId.value}.png`
      : `match-${props.match.id}-${mode.value}.png`,
  drawnFrom: () => [
    template.value,
    mode.value,
    scheduleSide.value,
    localPhotoUrl.value,
    props.blurb,
    accentPreference.value,
    motdPick.value,
  ],
});

watch(
  () => props.open,
  isOpen => {
    if (!isOpen) return;
    // Reset transient state on open, but keep defaults sensible.
    fileError.value = null;
    imageError.value = '';
    mode.value = isCompleted.value ? 'result' : 'preview';
    // The Match of the Week card wins when this match is the pick:
    // whoever pressed share on the MOTW strip wants the MOTW frame, and
    // it is the one template no other match can use. Tournament Round is
    // the next highest-impact default.
    // A Fest match opens on the Fest Story, which only Fest matches get.
    if (props.isMotw) {
      template.value = 'motw';
    } else if (isFest.value) {
      template.value = 'fest';
    } else if (hasTournamentRound.value) {
      template.value = 'tournament-round';
    } else {
      template.value = 'overlay';
    }
    // Default the accent to the viewer's own club when they are on one
    // of these two teams and that club's color is actually usable —
    // otherwise leave it automatic rather than preselecting an option
    // that resolves to something else.
    const side = viewerSide.value;
    const sideOption = side
      ? accentOptions.value.find(o => o.value === side)
      : null;
    accentPreference.value = sideOption && !sideOption.disabled ? side : 'auto';
    templateChosen.value = false;
    if (isFest.value) {
      loadMatchup();
      loadMotd();
    } else {
      motdPick.value = null;
    }
    // The viewer's own team first; otherwise the home side.
    teamCard.reset(viewerSide.value === 'away' ? 'away' : 'home');
    // SB-2006: the renderer names the card; nothing is picked.
    if (props.renderTemplate) {
      if (props.renderMode) mode.value = props.renderMode;
      teamCard.side.value = props.renderSide === 'away' ? 'away' : 'home';
      chooseTemplate(props.renderTemplate);
    }
  },
  { immediate: true }
);

// SB-2006: render mode's answer — 'loading' until every request the
// chosen card draws from has answered, then 'ready', or an error naming
// why this card cannot be drawn for this match. Null outside render mode.
const renderState = computed(() => {
  if (!props.renderTemplate) return null;
  if (!TEMPLATES.some(t => t.value === props.renderTemplate))
    return 'error:unknown-template';
  if (isFest.value && (!matchupDone.value || !motdDone.value)) return 'loading';
  if (!availableTemplates.value.some(t => t.value === template.value))
    return 'error:template-unavailable';
  if (isTeamCardTemplate.value) {
    if (teamCardError.value) return 'error:team-card';
    if (!teamCardData.value) return 'loading';
  }
  return 'ready';
});
watch(
  renderState,
  state => {
    if (state) emit('render-state', state);
  },
  { immediate: true }
);

const revokeLocalUrl = () => {
  if (localPhotoUrl.value) {
    URL.revokeObjectURL(localPhotoUrl.value);
    localPhotoUrl.value = null;
  }
};

const onFileChange = e => {
  const file = e.target.files?.[0];
  if (!file) return;
  fileError.value = null;
  imageError.value = '';

  if (!ACCEPTED_TYPES.includes(file.type)) {
    fileError.value = 'Photo must be a JPEG or PNG.';
    return;
  }
  if (file.size > MAX_PHOTO_BYTES) {
    fileError.value = `Photo is too large (max 5 MB). Got ${formatBytes(file.size)}.`;
    return;
  }

  revokeLocalUrl();
  photoFile.value = file;
  localPhotoUrl.value = URL.createObjectURL(file);
};

// Upload the source photo to R2 so it's persisted on the match. Returns
// true on success, false on graceful failure (we still let the user
// download the card).
const ensurePhotoUploaded = async () => {
  if (!photoFile.value || uploadedKey.value) return true;
  // SB-659: viewers without edit rights can still build and download a
  // card — the photo just stays local to their browser. Skip the request
  // rather than firing one the backend will refuse, which would put a
  // permission error in front of someone doing nothing wrong.
  if (!props.canPersistPhoto) return true;

  const formData = new FormData();
  formData.append('file', photoFile.value);

  try {
    const data = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/matches/${props.match.id}/photo`,
      { method: 'POST', body: formData }
    );
    uploadedKey.value = data?.photo_key || null;
    emit('photo-uploaded', data);
    return true;
  } catch (err) {
    // apiRequest surfaces the FastAPI `detail` as err.message — we lose
    // the HTTP code, so match known phrases to give a useful UI.
    // Either way we don't block card generation; user still gets a PNG.
    const msg = err?.message || '';
    if (msg.includes('Cloudflare R2 is not configured')) {
      imageError.value =
        'Photo storage is not configured. Card will download but the photo will not be saved to the match.';
    } else if (msg.includes('permission')) {
      imageError.value =
        'You do not have permission to save a photo for this match. Card will download but not be saved.';
    } else {
      imageError.value =
        'Failed to upload photo to storage. Card will still download.';
    }
    return false;
  }
};

const onClose = () => {
  revokeLocalUrl();
  dropHeldCard();
  photoFile.value = null;
  uploadedKey.value = null;
  emit('close');
};

// What the preview and the full-size card both draw.
const card = computed(() => ({
  match: props.match,
  photoSrc: localPhotoUrl.value,
  events: props.events,
  mode: mode.value,
  goalEventId: props.renderGoal,
  template: template.value,
  blurb: props.blurb,
  weekNumber: props.weekNumber,
  accentPreference: accentPreference.value,
  matchup: matchup.value,
  schedule: schedule.value,
  path: path.value,
  motd: motdPick.value,
}));
</script>

<style scoped>
/* Offscreen host for the full-size capture card. Positioned far offscreen
   but kept in normal flow so html2canvas can read computed styles. */
.ig-capture-host {
  position: fixed;
  top: 0;
  left: -10000px;
  width: 1080px;
  height: 1080px;
  pointer-events: none;
}

/* SB-2006: render mode. The card at the top left, where a headless browser's
   screenshot of it is the PNG. */
.ig-render .ig-capture-host {
  left: 0;
}
</style>
