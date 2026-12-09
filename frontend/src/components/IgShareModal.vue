<template>
  <!-- SB-32: Instagram share modal. Generates a 1080×1080 PNG (1080×1920 for
       the Fest Story, SB-1883) via html2canvas from <IgShareCard>, uploads the
       source photo to R2 for persistence. -->
  <div
    v-if="open"
    class="ig-modal-backdrop"
    :class="{ 'ig-render': !!renderTemplate }"
    data-testid="ig-share-modal"
    @click.self="onClose"
  >
    <div class="ig-modal-panel" role="dialog" aria-modal="true">
      <header class="ig-modal-header">
        <h2 class="ig-modal-title">Share to Instagram</h2>
        <button
          @click="onClose"
          data-testid="ig-close-button"
          class="ig-modal-close"
          aria-label="Close"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            class="w-5 h-5"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M6 18L18 6M6 6l12 12"
            />
          </svg>
        </button>
      </header>

      <div class="ig-modal-body">
        <!-- Mode toggle (only meaningful if both modes are available) -->
        <div
          v-if="canPickMode && !isTeamCardTemplate"
          class="ig-mode-toggle"
          role="tablist"
        >
          <button
            role="tab"
            :aria-selected="mode === 'preview'"
            data-testid="ig-mode-preview"
            class="ig-mode-button"
            :class="{ 'ig-mode-active': mode === 'preview' }"
            @click="mode = 'preview'"
          >
            Preview
          </button>
          <button
            role="tab"
            :aria-selected="mode === 'result'"
            data-testid="ig-mode-result"
            class="ig-mode-button"
            :class="{ 'ig-mode-active': mode === 'result' }"
            @click="mode = 'result'"
          >
            Result
          </button>
        </div>

        <!-- Template picker -->
        <div
          class="ig-template-picker"
          role="radiogroup"
          aria-label="Card template"
          data-testid="ig-template-picker"
        >
          <button
            v-for="opt in availableTemplates"
            :key="opt.value"
            type="button"
            role="radio"
            :aria-checked="template === opt.value"
            :data-testid="`ig-template-${opt.value}`"
            class="ig-template-option"
            :class="{ 'ig-template-active': template === opt.value }"
            @click="chooseTemplate(opt.value)"
          >
            <span class="ig-template-label">{{ opt.label }}</span>
            <span class="ig-template-sub">{{ opt.sub }}</span>
          </button>
        </div>

        <!-- SB-1917: which team's Fest schedule the card shows. -->
        <div
          v-if="isTeamCardTemplate"
          class="ig-accent-picker"
          data-testid="ig-schedule-team-picker"
        >
          <span class="ig-accent-heading">Team</span>
          <div role="radiogroup" aria-label="Team" class="ig-accent-row">
            <button
              v-for="opt in scheduleTeamOptions"
              :key="opt.value"
              type="button"
              role="radio"
              :aria-checked="scheduleSide === opt.value"
              :data-testid="`ig-schedule-team-${opt.value}`"
              class="ig-accent-option"
              :class="{ 'ig-accent-active': scheduleSide === opt.value }"
              @click="scheduleSide = opt.value"
            >
              <span class="ig-accent-label">{{ opt.label }}</span>
            </button>
          </div>
        </div>
        <!-- SB-659: accent picker. Defaults to the viewer's own club when
             they are on one of these teams, since that is almost always the
             feed the card is going to. -->
        <!-- The Fest cards keep the Fest palette: no team colors to pick. -->
        <div
          v-if="!isFestTemplate"
          class="ig-accent-picker"
          data-testid="ig-accent-picker"
        >
          <span class="ig-accent-heading">Card colors</span>
          <div role="radiogroup" aria-label="Card colors" class="ig-accent-row">
            <button
              v-for="opt in accentOptions"
              :key="opt.value"
              type="button"
              role="radio"
              :aria-checked="accentPreference === opt.value"
              :disabled="opt.disabled"
              :title="opt.reason || `Use ${opt.label} colors`"
              :data-testid="`ig-accent-${opt.value}`"
              class="ig-accent-option"
              :class="{
                'ig-accent-active': accentPreference === opt.value,
                'ig-accent-disabled': opt.disabled,
              }"
              @click="!opt.disabled && (accentPreference = opt.value)"
            >
              <span
                class="ig-accent-swatch"
                :style="{ background: opt.color || 'transparent' }"
              ></span>
              <span class="ig-accent-label">{{ opt.label }}</span>
            </button>
          </div>
          <p
            v-if="unavailableAccentReason"
            class="ig-accent-note"
            data-testid="ig-accent-note"
          >
            {{ unavailableAccentReason }}
          </p>
        </div>

        <!-- Photo picker -->
        <label
          v-if="!isTeamCardTemplate"
          class="ig-file-picker"
          data-testid="ig-file-picker"
        >
          <input
            ref="fileInput"
            type="file"
            accept="image/jpeg,image/png"
            class="sr-only"
            data-testid="ig-file-input"
            @change="onFileChange"
          />
          <span class="ig-file-picker-cta">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              class="w-5 h-5"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M3 16v2a2 2 0 002 2h14a2 2 0 002-2v-2M16 8l-4-4m0 0L8 8m4-4v12"
              />
            </svg>
            <span>{{ photoFile ? 'Replace photo' : 'Choose photo' }}</span>
          </span>
          <span
            v-if="photoFile"
            class="ig-file-meta"
            data-testid="ig-file-meta"
          >
            {{ photoFile.name }} ({{ formatBytes(photoFile.size) }})
          </span>
        </label>

        <p
          v-if="needsPhotoHint"
          class="ig-photo-hint"
          data-testid="ig-photo-hint"
        >
          Fest Photo is built around your photo — add one from the match.
        </p>

        <p v-if="fileError" class="ig-error" data-testid="ig-file-error">
          {{ fileError }}
        </p>

        <!-- Scaled preview (visible) -->
        <p
          v-if="isTeamCardTemplate && !teamCard"
          class="ig-photo-hint"
          data-testid="ig-schedule-status"
        >
          {{ scheduleError || 'Loading…' }}
        </p>
        <div
          v-if="!isTeamCardTemplate || teamCard"
          class="ig-preview-frame"
          :class="`ig-preview-frame--${cardShape}`"
        >
          <div
            class="ig-preview-scaler"
            :class="`ig-preview-scaler--${cardShape}`"
          >
            <IgShareCard
              :match="match"
              :photo-src="localPhotoUrl"
              :events="events"
              :mode="mode"
              :goal-event-id="renderGoal"
              :template="template"
              :blurb="blurb"
              :week-number="weekNumber"
              :accent-preference="accentPreference"
              :matchup="matchup"
              :schedule="schedule"
              :path="path"
              :motd="motdPick"
              data-testid="ig-preview-card"
            />
          </div>
        </div>

        <p v-if="uploadError" class="ig-error" data-testid="ig-upload-error">
          {{ uploadError }}
        </p>

        <!-- Actions -->
        <div class="ig-actions">
          <button
            class="ig-action-button ig-action-secondary"
            data-testid="ig-copy-button"
            :disabled="busy || captureBlocked"
            @click="onCopy"
          >
            <span v-if="status === 'copying'">Copying…</span>
            <span v-else-if="status === 'copied'">Copied!</span>
            <span v-else>Copy to clipboard</span>
          </button>
          <button
            class="ig-action-button ig-action-primary"
            data-testid="ig-download-button"
            :disabled="busy || captureBlocked"
            @click="onDownload"
          >
            <span v-if="status === 'downloading'">Generating…</span>
            <span v-else-if="preparedFile">Ready — tap to save</span>
            <span v-else-if="useShareSheet">Save image</span>
            <span v-else>Download PNG</span>
          </button>
        </div>

        <InstagramMotdPost
          v-if="template === 'fest-motd' && motdPick && !renderTemplate"
          :match-id="match.id"
          :photo-chosen="!!localPhotoUrl"
        />
        <!-- SB-2099: any Fest match's Story card, in the chosen mode. -->
        <InstagramMatchStoryPost
          v-if="template === 'fest' && !renderTemplate"
          :match-id="match.id"
          :mode="mode"
          :photo-chosen="!!localPhotoUrl"
        />

        <p class="ig-hint" data-testid="ig-hint">
          <template v-if="cardShape === 'portrait'">
            The card is generated at 1080×1350 — Instagram's portrait post size.
            Paste it into a new post.
          </template>
          <template v-else-if="isStory">
            The card is generated at 1080×1920 — Instagram Story size. Add it to
            your Story.
          </template>
          <template v-else>
            The card is generated at 1080×1080 — Instagram's square size. Paste
            it into a new post.
          </template>
        </p>
      </div>
    </div>

    <!-- Offscreen full-size card used for html2canvas capture.
         Kept in the DOM so html2canvas can read computed styles, but
         translated offscreen so it doesn't affect layout. -->
    <div
      class="ig-capture-host"
      :style="{ height: `${cardSize.height}px` }"
      aria-hidden="true"
    >
      <IgShareCard
        v-if="!isTeamCardTemplate || teamCard"
        ref="captureCard"
        :match="match"
        :photo-src="localPhotoUrl"
        :events="events"
        :mode="mode"
        :goal-event-id="renderGoal"
        :template="template"
        :blurb="blurb"
        :week-number="weekNumber"
        :accent-preference="accentPreference"
        :matchup="matchup"
        :schedule="schedule"
        :path="path"
        :motd="motdPick"
        data-testid="ig-capture-card"
      />
    </div>
  </div>
</template>

<script>
import { computed, ref, shallowRef, watch } from 'vue';
import html2canvas from 'html2canvas';
import {
  inlineSvgsAsImages,
  withHtml2canvasBaselineFix,
} from '../utils/igCapture';
import IgShareCard from './IgShareCard.vue';
import InstagramMotdPost from './InstagramMotdPost.vue';
import InstagramMatchStoryPost from './InstagramMatchStoryPost.vue';
import { downloadBlob, prefersShareSheet, shareFile } from '../utils/saveImage';
import { isUsableAccent, MT_ACCENT } from '@/composables/useIgShareData';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '../config/api';
import { isFestTournament } from '@/utils/festCard';
import { motdPickFor } from '@/utils/festMotd';
import { teamPath } from '@/utils/teamPath';
import {
  groupFinish,
  opponentInitials,
  rowDensity,
  scheduleEyebrow,
  schedulePhase,
  scheduleRecord,
  scheduleRows,
  teamGroup,
  topScorers,
} from '@/utils/festSchedule';

const MAX_PHOTO_BYTES = 5 * 1024 * 1024;
const ACCEPTED_TYPES = ['image/jpeg', 'image/png'];

// Order matters — drives the picker's left-to-right tab order.
const TEMPLATES = [
  {
    value: 'overlay',
    label: 'Photo Overlay',
    sub: 'Photo full-bleed',
  },
  {
    value: 'split',
    label: 'Brand Split',
    sub: 'Panel + photo',
  },
  {
    value: 'tournament-round',
    label: 'Tournament Round',
    sub: 'Quarterfinal / Final',
    tournamentOnly: true,
  },
  // SB-1918: one team's road through a knockout tournament (GA Cup):
  // its group, then each bracket round to the final.
  {
    value: 'team-path',
    label: "Team's Path",
    sub: '4:5 · Knockout road',
    tournamentOnly: true,
    teamCard: 'path',
  },
  {
    value: 'team-path-story',
    label: 'Path Story',
    sub: '9:16 · Knockout road',
    tournamentOnly: true,
    teamCard: 'path',
  },
  {
    value: 'stadium',
    label: 'Stadium',
    sub: 'No photo needed',
  },
  {
    value: 'motw',
    label: 'Match of the Week',
    sub: 'MT weekly pick',
    motwOnly: true,
  },
  {
    value: 'fest',
    label: 'Fest Story',
    sub: '9:16 · Stats',
    festOnly: true,
  },
  {
    value: 'fest-photo',
    label: 'Fest Photo',
    sub: '9:16 · Your photo',
    festOnly: true,
    wantsPhoto: true,
  },
  {
    value: 'fest-post',
    label: 'Fest Post',
    sub: 'Square · Feed',
    festOnly: true,
  },
  // SB-1917: one team's whole Fest, as a preview, a running record or a
  // recap depending on how many of its matches are final.
  {
    value: 'fest-schedule',
    label: 'Schedule Post',
    sub: '4:5 · Team schedule',
    festOnly: true,
    teamCard: 'schedule',
  },
  {
    value: 'fest-schedule-story',
    label: 'Schedule Story',
    sub: '9:16 · Team schedule',
    festOnly: true,
    teamCard: 'schedule',
  },
  // SB-1930: the tournament Match of the Day. Like MOTW, only for the match
  // that actually is the pick.
  {
    value: 'fest-motd',
    label: 'Match of the Day',
    sub: '9:16 · Daily pick',
    festOnly: true,
    motdOnly: true,
  },
];

// Cards about one team rather than this match: which kind each template is.
const TEAM_CARD_KIND = Object.fromEntries(
  TEMPLATES.filter(t => t.teamCard).map(t => [t.value, t.teamCard])
);

const FEST_TEMPLATES = new Set(
  TEMPLATES.filter(t => t.festOnly).map(t => t.value)
);

// Templates drawing inline SVG, which html2canvas leaves out (SB-1916).
const SVG_TEMPLATES = new Set([
  ...FEST_TEMPLATES,
  ...TEMPLATES.filter(t => t.teamCard === 'path').map(t => t.value),
]);

// Every template is Instagram's square post size except the Fest Story,
// which is a 9:16 Story (SB-1883).
const CARD_SIZES = {
  fest: { width: 1080, height: 1920 },
  'fest-photo': { width: 1080, height: 1920 },
  'fest-schedule': { width: 1080, height: 1350 },
  'fest-schedule-story': { width: 1080, height: 1920 },
  'team-path': { width: 1080, height: 1350 },
  'team-path-story': { width: 1080, height: 1920 },
  'fest-motd': { width: 1080, height: 1920 },
};
const SQUARE = { width: 1080, height: 1080 };

const formatBytes = bytes => {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
};

export default {
  name: 'IgShareModal',
  components: { IgShareCard, InstagramMotdPost, InstagramMatchStoryPost },
  props: {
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
  },
  emits: ['close', 'photo-uploaded', 'render-state'],
  setup(props, { emit }) {
    const authStore = useAuthStore();
    const fileInput = ref(null);
    const captureCard = ref(null);

    const photoFile = ref(null);
    const localPhotoUrl = ref(null);
    const fileError = ref(null);
    const uploadError = ref(null);
    const status = ref(null); // 'downloading' | 'copying' | 'copied'
    const uploadedKey = ref(null);

    const isCompleted = computed(
      () => props.match?.match_status === 'completed'
    );
    const canPickMode = computed(() => isCompleted.value);

    const mode = ref('preview');
    const template = ref('overlay');
    // 'auto' | 'home' | 'away' | 'mt'
    const accentPreference = ref('auto');

    const hasTournamentRound = computed(() => !!props.match?.tournament_round);
    const isFest = computed(() => isFestTournament(props.match));

    const cardSize = computed(() => CARD_SIZES[template.value] || SQUARE);
    const isStory = computed(() => cardSize.value.height === 1920);
    // 'square' 1080×1080, 'portrait' 1080×1350, 'story' 1080×1920.
    const cardShape = computed(() => {
      const h = cardSize.value.height;
      if (h === SQUARE.height) return 'square';
      return h === 1920 ? 'story' : 'portrait';
    });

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
        if (
          motdPick.value &&
          !templateChosen.value &&
          template.value === 'fest'
        )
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

    // SB-1917 / SB-1918: cards about one team — the Fest Team Schedule and
    // the Team's Path. Loaded for the chosen team when such a template is
    // picked; cached per kind and team for this open.
    const teamCardKind = computed(() => TEAM_CARD_KIND[template.value] || null);
    const isTeamCardTemplate = computed(() => !!teamCardKind.value);
    const scheduleSide = ref('home');
    const scheduleCache = ref({});
    const scheduleError = ref(null);
    const scheduleTeamOptions = computed(() => [
      { value: 'home', label: props.match?.home_team_name || 'Home' },
      { value: 'away', label: props.match?.away_team_name || 'Away' },
    ]);
    const scheduleTeamId = computed(() =>
      scheduleSide.value === 'away'
        ? props.match?.away_team_id
        : props.match?.home_team_id
    );
    const teamCard = computed(() =>
      teamCardKind.value
        ? scheduleCache.value[
            `${teamCardKind.value}:${scheduleTeamId.value}`
          ] || null
        : null
    );
    const schedule = computed(() =>
      teamCardKind.value === 'schedule' ? teamCard.value : null
    );
    const path = computed(() =>
      teamCardKind.value === 'path' ? teamCard.value : null
    );
    const captureBlocked = computed(
      () => isTeamCardTemplate.value && !teamCard.value
    );

    const api = path => authStore.apiRequest(`${getApiBaseUrl()}${path}`);

    // The recap's extras. Either may come back empty; the card then leaves
    // that line out rather than showing a zero.
    const loadGroupFinish = async (matches, teamId) => {
      const group = teamGroup(matches, teamId);
      if (!group) return { group: null, finish: null };
      const q = new URLSearchParams({
        group,
        age_group_id: String(props.match.age_group_id),
        limit: '200',
      });
      try {
        const data = await api(
          `/api/tournaments/${props.match.tournament_id}/matches?${q}`
        );
        return { group, finish: groupFinish(data?.matches, teamId) };
      } catch {
        return { group, finish: null };
      }
    };
    const loadScorers = async (rows, teamId) => {
      const finals = rows.filter(r => r.status === 'final');
      const lists = await Promise.all(
        finals.map(r => api(`/api/matches/${r.id}/live/events`).catch(() => []))
      );
      return topScorers(lists.flat(), teamId);
    };

    const loadTeamCard = async () => {
      const m = props.match;
      const teamId = scheduleTeamId.value;
      const kind = teamCardKind.value;
      const key = `${kind}:${teamId}`;
      if (!kind || !m?.tournament_id || !teamId || scheduleCache.value[key])
        return;
      scheduleError.value = null;
      const side = scheduleSide.value;
      const teamName = side === 'away' ? m.away_team_name : m.home_team_name;
      const club = side === 'away' ? m.away_team_club : m.home_team_club;
      const age = m.age_group_name;
      const teamMeta = {
        teamName,
        teamLogoUrl: club?.logo_url || null,
        teamInitials: opponentInitials(teamName),
        ageGroup: age && age !== 'Unknown' ? age : null,
      };
      const store = card => {
        scheduleCache.value = { ...scheduleCache.value, [key]: card };
      };
      try {
        const q = new URLSearchParams({ team_id: String(teamId), limit: '50' });
        if (m.age_group_id) q.set('age_group_id', String(m.age_group_id));
        const data = await api(
          `/api/tournaments/${m.tournament_id}/matches?${q}`
        );
        const matches = data?.matches || [];
        if (kind === 'path') {
          if (!matches.length) {
            scheduleError.value =
              'No matches found for this team in this tournament.';
            return;
          }
          store({
            ...teamMeta,
            tournamentName: m.tournament_name || null,
            ...teamPath(matches, teamId, m.tournament_location),
          });
          return;
        }
        const rows = scheduleRows(matches, teamId, m.tournament_location);
        if (!rows.length) {
          scheduleError.value = 'No Fest matches found for this team.';
          return;
        }
        const phase = schedulePhase(rows);
        const extras =
          phase === 'recap'
            ? {
                ...(await loadGroupFinish(matches, teamId)),
                scorers: await loadScorers(rows, teamId),
              }
            : { group: null, finish: null, scorers: null };
        store({
          ...teamMeta,
          phase,
          eyebrow: scheduleEyebrow(phase, rows),
          rows,
          record: scheduleRecord(rows),
          density: rowDensity(rows.length),
          ...extras,
        });
      } catch {
        scheduleError.value = "Couldn't load this team's matches. Try again.";
      }
    };

    watch(
      [() => props.open, isTeamCardTemplate, scheduleTeamId, teamCardKind],
      ([isOpen, isSchedule]) => {
        if (isOpen && isSchedule) loadTeamCard();
      }
    );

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
      return blocked
        .map(o => `${o.label}: ${o.reason.toLowerCase()}`)
        .join(' · ');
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

    watch(
      () => props.open,
      isOpen => {
        if (!isOpen) return;
        // Reset transient state on open, but keep defaults sensible.
        fileError.value = null;
        uploadError.value = null;
        status.value = null;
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
        accentPreference.value =
          sideOption && !sideOption.disabled ? side : 'auto';
        templateChosen.value = false;
        if (isFest.value) {
          loadMatchup();
          loadMotd();
        } else {
          motdPick.value = null;
        }
        // The viewer's own team first; otherwise the home side.
        scheduleSide.value = viewerSide.value === 'away' ? 'away' : 'home';
        scheduleCache.value = {};
        scheduleError.value = null;
        // SB-2006: the renderer names the card; nothing is picked.
        if (props.renderTemplate) {
          if (props.renderMode) mode.value = props.renderMode;
          scheduleSide.value = props.renderSide === 'away' ? 'away' : 'home';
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
      if (isFest.value && (!matchupDone.value || !motdDone.value))
        return 'loading';
      if (!availableTemplates.value.some(t => t.value === template.value))
        return 'error:template-unavailable';
      if (isTeamCardTemplate.value) {
        if (scheduleError.value) return 'error:team-card';
        if (!teamCard.value) return 'loading';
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
      uploadError.value = null;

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
          uploadError.value =
            'Photo storage is not configured. Card will download but the photo will not be saved to the match.';
        } else if (msg.includes('permission')) {
          uploadError.value =
            'You do not have permission to save a photo for this match. Card will download but not be saved.';
        } else {
          uploadError.value =
            'Failed to upload photo to storage. Card will still download.';
        }
        return false;
      }
    };

    const captureBlob = async () => {
      const el = captureCard.value?.root;
      if (!el) throw new Error('Capture card not mounted');

      // html2canvas rasterises from computed styles at call time. If a
      // webfont hasn't finished loading it silently falls back, so the
      // on-screen preview looks right while the downloaded PNG — the
      // thing that actually gets posted — is set in a fallback face.
      // Wait for the headline font specifically, then for the rest.
      if (document.fonts) {
        try {
          await document.fonts.load('400 116px Anton');
          if (FEST_TEMPLATES.has(template.value)) {
            await document.fonts.load('italic 900 74px "Barlow Condensed"');
          }
          await document.fonts.ready;
        } catch {
          // A font that fails to load shouldn't block the download; the
          // card still renders, just in the fallback face.
        }
      }

      const { width, height } = cardSize.value;
      const canvas = await withHtml2canvasBaselineFix(() =>
        html2canvas(el, {
          backgroundColor: '#0b0b0d',
          scale: 1, // Already rendered at full size.
          useCORS: true,
          allowTaint: false,
          logging: false,
          width,
          height,
          windowWidth: width,
          windowHeight: height,
          // The Fest mesas are inline SVG, which html2canvas leaves out of
          // the PNG; draw them as images instead (SB-1916).
          onclone: SVG_TEMPLATES.has(template.value)
            ? (_doc, clonedEl) => inlineSvgsAsImages(clonedEl)
            : undefined,
        })
      );

      return await new Promise(resolve => {
        canvas.toBlob(blob => resolve(blob), 'image/png');
      });
    };

    const busy = computed(() => status.value !== null);

    // Phones get the share sheet ("Save Image", Instagram) rather than a
    // download that an iPhone files away in the Files app (SB-1923).
    const useShareSheet = prefersShareSheet();
    // A finished card waiting for a second tap: Safari refused the share
    // because drawing the card outlasted the first tap.
    const preparedFile = shallowRef(null);

    const downloadName = () =>
      isTeamCardTemplate.value
        ? `${template.value}-${scheduleTeamId.value}.png`
        : `match-${props.match.id}-${mode.value}.png`;

    const shareOrHold = async file => {
      const outcome = await shareFile(file);
      preparedFile.value = outcome === 'needs-tap' ? file : null;
    };

    const onDownload = async () => {
      if (busy.value) return;
      // Second tap: share the card already drawn, inside this tap.
      if (preparedFile.value) {
        try {
          await shareOrHold(preparedFile.value);
        } catch (err) {
          console.error('Failed to share card:', err);
          preparedFile.value = null;
          uploadError.value = "Couldn't open sharing. Try again.";
        }
        return;
      }
      status.value = 'downloading';
      try {
        await ensurePhotoUploaded();
        const blob = await captureBlob();
        if (useShareSheet) {
          const file = new File([blob], downloadName(), { type: 'image/png' });
          try {
            await shareOrHold(file);
          } catch (err) {
            // The share sheet failed outright: fall back to a download.
            console.error('Share sheet failed, downloading instead:', err);
            downloadBlob(blob, downloadName());
          }
        } else {
          downloadBlob(blob, downloadName());
        }
        status.value = null;
      } catch (err) {
        console.error('Failed to generate share card:', err);
        uploadError.value = 'Failed to generate the share card. Try again.';
        status.value = null;
      }
    };

    // A changed card makes a held one stale.
    watch(
      () => [
        template.value,
        mode.value,
        scheduleSide.value,
        localPhotoUrl.value,
        props.blurb,
        accentPreference.value,
        motdPick.value,
      ],
      () => {
        preparedFile.value = null;
      }
    );

    const onCopy = async () => {
      if (busy.value) return;
      status.value = 'copying';
      try {
        // clipboard.write() runs now, inside the tap, with the PNG still to
        // come: Safari refuses a write made after the card has been drawn
        // (SB-1923). Chrome takes the promise too.
        const png = ensurePhotoUploaded().then(() => captureBlob());
        await navigator.clipboard.write([
          new ClipboardItem({ 'image/png': png }),
        ]);
        status.value = 'copied';
        setTimeout(() => {
          if (status.value === 'copied') status.value = null;
        }, 2000);
      } catch (err) {
        console.error('Failed to copy share card:', err);
        uploadError.value = useShareSheet
          ? 'Failed to copy to clipboard. Try Save image instead.'
          : 'Failed to copy to clipboard. Try Download PNG instead.';
        status.value = null;
      }
    };

    const onClose = () => {
      revokeLocalUrl();
      preparedFile.value = null;
      photoFile.value = null;
      uploadedKey.value = null;
      emit('close');
    };

    return {
      fileInput,
      captureCard,
      photoFile,
      localPhotoUrl,
      fileError,
      uploadError,
      status,
      mode,
      template,
      availableTemplates,
      cardSize,
      cardShape,
      isStory,
      isTeamCardTemplate,
      scheduleSide,
      scheduleTeamOptions,
      schedule,
      path,
      teamCard,
      scheduleError,
      captureBlocked,
      needsPhotoHint,
      isFestTemplate,
      matchup,
      motdPick,
      chooseTemplate,
      accentPreference,
      accentOptions,
      unavailableAccentReason,
      isCompleted,
      canPickMode,
      busy,
      onFileChange,
      onDownload,
      onCopy,
      useShareSheet,
      preparedFile,
      onClose,
      formatBytes,
    };
  },
};
</script>

<style scoped>
.ig-modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 50;
  padding: 16px;
  overflow-y: auto;
}

.ig-modal-panel {
  background: rgb(var(--color-card));
  border-radius: 12px;
  width: 100%;
  max-width: 560px;
  max-height: calc(100vh - 32px);
  overflow-y: auto;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
}

.ig-modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid rgb(var(--color-line));
}

.ig-modal-title {
  font-size: 18px;
  font-weight: 600;
  color: rgb(var(--color-fg));
  margin: 0;
}

.ig-modal-close {
  background: transparent;
  border: none;
  cursor: pointer;
  color: rgb(var(--color-fg-muted));
  padding: 6px;
  border-radius: 6px;
}

.ig-modal-close:hover {
  background: rgb(var(--color-surface-alt));
  color: rgb(var(--color-fg));
}

.ig-modal-body {
  padding: 16px 20px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.ig-mode-toggle {
  display: inline-flex;
  border-radius: 8px;
  background: rgb(var(--color-surface-alt));
  padding: 4px;
  align-self: flex-start;
  gap: 2px;
}

.ig-mode-button {
  border: none;
  background: transparent;
  padding: 6px 16px;
  font-size: 13px;
  font-weight: 500;
  color: rgb(var(--color-fg-muted));
  border-radius: 6px;
  cursor: pointer;
}

.ig-mode-active {
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}

.ig-template-picker {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

@media (min-width: 600px) {
  .ig-template-picker {
    grid-template-columns: repeat(4, 1fr);
  }
}

.ig-template-option {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 12px;
  border-radius: 8px;
  background: rgb(var(--color-surface-alt));
  border: 2px solid rgb(var(--color-line));
  cursor: pointer;
  text-align: left;
  transition: all 0.15s ease;
}

.ig-template-option:hover {
  background: rgb(var(--color-surface-alt));
}

/* The selected tile is dark with light text in both themes. Qualified with
   the base class (and :hover) so the hover rule above cannot repaint it
   light underneath its light text — which a tap leaves stuck on touch
   screens, making the chosen template unreadable (SB-1883). */
.ig-template-option.ig-template-active,
.ig-template-option.ig-template-active:hover {
  background: rgb(var(--color-fg));
  border-color: rgb(var(--color-fg));
  color: rgb(var(--color-card));
}

/* In dark mode --color-fg is light, so use the darkest surface instead and
   let the border carry the selection. */
:global(.dark .ig-template-option.ig-template-active),
:global(.dark .ig-template-option.ig-template-active:hover) {
  background: rgb(var(--color-surface));
  border-color: rgb(var(--color-fg));
  color: rgb(var(--color-fg));
}

.ig-template-label {
  font-size: 13px;
  font-weight: 700;
}

.ig-template-sub {
  font-size: 11px;
  color: rgb(var(--color-fg-muted));
}

.ig-template-active .ig-template-sub {
  color: rgb(var(--color-card));
  opacity: 0.8;
}

:global(.dark .ig-template-active .ig-template-sub) {
  color: rgb(var(--color-fg));
}

/* SB-659: accent picker */
.ig-accent-picker {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ig-accent-heading {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: rgb(var(--color-fg-muted));
}

.ig-accent-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.ig-accent-option {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 8px;
  background: rgb(var(--color-surface-alt));
  border: 2px solid rgb(var(--color-line));
  cursor: pointer;
  transition: all 0.15s ease;
  min-width: 0;
}

.ig-accent-option:hover:not(.ig-accent-disabled) {
  background: rgb(var(--color-surface-alt));
}

.ig-accent-active {
  background: rgb(var(--color-fg));
  border-color: rgb(var(--color-fg));
  color: rgb(var(--color-card));
}

/* Disabled must stay readable. Fading toward the panel colour is what put
   several of these at 1.11:1 contrast in dark mode (SB-897); state the
   unavailability with a muted token instead. */
.ig-accent-disabled {
  cursor: not-allowed;
  color: rgb(var(--color-fg-muted));
  background: rgb(var(--color-surface-alt));
  border-style: dashed;
}

.ig-accent-swatch {
  width: 16px;
  height: 16px;
  flex-shrink: 0;
  border-radius: 4px;
  /* Outline so a dark or absent swatch is still a visible chip rather
     than a hole in the button. */
  box-shadow: inset 0 0 0 1px rgba(100, 116, 139, 0.55);
}

.ig-accent-label {
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 160px;
}

.ig-accent-note {
  font-size: 11px;
  color: rgb(var(--color-fg-muted));
  margin: 0;
}

.ig-file-picker {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  cursor: pointer;
}

.ig-file-picker-cta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 8px;
  background: rgb(var(--color-fg));
  color: rgb(var(--color-card));
  font-size: 13px;
  font-weight: 600;
}

.ig-file-meta {
  font-size: 12px;
  color: rgb(var(--color-fg-muted));
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border-width: 0;
}

.ig-error {
  color: rgb(239 68 68);
  font-size: 13px;
  margin: 0;
}

.ig-photo-hint {
  color: rgb(var(--color-fg-muted));
  font-size: 13px;
  margin: 0;
}

/* Preview frame: shows the IgShareCard scaled to fit modal width.
   The card itself is rendered at 1080×1080 and scaled visually via
   CSS transform — the offscreen capture card stays at full size. */
.ig-preview-frame {
  width: 100%;
  aspect-ratio: 1 / 1;
  overflow: hidden;
  border-radius: 8px;
  /* Deliberately NOT a theme token. This is the letterbox behind the
     1080x1080 card, and the card is dark-designed whatever theme the author
     is using -- it is an exported image, not UI. Tokenising this would make
     the preview surface disagree with the PNG people actually post. */
  background: #0f172a;
  position: relative;
}

.ig-preview-scaler {
  position: absolute;
  top: 0;
  left: 0;
  width: 1080px;
  height: 1080px;
  transform-origin: top left;
  /* The actual scale is set per-element in CSS via container query.
     For typical modal widths (~480px) this is roughly 0.44. */
  transform: scale(0.44);
}

@media (min-width: 600px) {
  .ig-preview-scaler {
    transform: scale(0.48);
  }
}

/* SB-1883: the Fest Story is 1080×1920. The frame is sized to the scaled
   card (1080·s × 1920·s) and centred, so the 9:16 preview fits the modal
   rather than being cropped to a square. */
.ig-preview-frame--story {
  aspect-ratio: auto;
  width: 281px; /* 1080 × 0.26 */
  height: 500px; /* 1920 × 0.26 */
  align-self: center;
}

.ig-preview-scaler--story {
  height: 1920px;
  transform: scale(0.26);
}

/* SB-1917: the Schedule Post is Instagram's 4:5 portrait post. */
.ig-preview-frame--portrait {
  aspect-ratio: auto;
  width: 324px; /* 1080 × 0.3 */
  height: 405px; /* 1350 × 0.3 */
  align-self: center;
}

.ig-preview-scaler--portrait {
  height: 1350px;
  transform: scale(0.3);
}

@media (min-width: 600px) {
  .ig-preview-frame--portrait {
    width: 432px; /* 1080 × 0.4 */
    height: 540px; /* 1350 × 0.4 */
  }

  .ig-preview-scaler--portrait {
    transform: scale(0.4);
  }

  .ig-preview-frame--story {
    width: 324px; /* 1080 × 0.3 */
    height: 576px; /* 1920 × 0.3 */
  }

  .ig-preview-scaler--story {
    transform: scale(0.3);
  }
}

.ig-actions {
  display: flex;
  gap: 10px;
  justify-content: flex-end;
}

.ig-action-button {
  padding: 10px 18px;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid transparent;
}

.ig-action-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.ig-template-option:disabled {
  cursor: not-allowed;
  color: rgb(var(--color-fg-muted));
  border-style: dashed;
}

.ig-action-primary {
  background: rgb(var(--color-fg));
  color: rgb(var(--color-card));
}

.ig-action-primary:hover:not(:disabled) {
  background: rgb(var(--color-fg-muted));
}

.ig-action-secondary {
  background: rgb(var(--color-card));
  color: rgb(var(--color-fg));
  border-color: rgb(var(--color-line));
}

.ig-action-secondary:hover:not(:disabled) {
  background: rgb(var(--color-surface-alt));
}

.ig-hint {
  font-size: 12px;
  color: rgb(var(--color-fg-muted));
  margin: 0;
}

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

/* SB-2006: render mode. Only the full-size card, at the top left, where a
   headless browser's screenshot of it is the PNG. */
.ig-render.ig-modal-backdrop {
  background: transparent;
  padding: 0;
}
.ig-render .ig-modal-panel {
  display: none;
}
.ig-render .ig-capture-host {
  left: 0;
}
</style>
