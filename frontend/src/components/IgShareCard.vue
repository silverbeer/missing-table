<template>
  <!--
    SB-32 share-card dispatcher. Renders the chosen template at exact
    1080×1080. Exposes a `root` ref that points at the inner template's
    root <div> so html2canvas can capture pixel-perfect output.
  -->
  <component
    :is="currentTemplate"
    ref="inner"
    :match="match"
    :photo-src="photoSrc"
    :photo-is-cross-origin="photoIsCrossOrigin"
    :events="events"
    :mode="mode"
    :goal-event-id="template === 'fest' ? goalEventId : null"
    :accent-preference="accentPreference"
    :blurb="blurb"
    :week-number="weekNumber"
    :matchup="template === 'fest' || isMotd ? matchup : null"
    :motd="isMotd ? motd : null"
    :schedule="isSchedule ? schedule : null"
    :path="isPath ? path : null"
    :format="isSchedule || isPath ? cardFormat : null"
  />
</template>

<script>
import { computed, ref, watch } from 'vue';
import IgOverlay from './ig/IgOverlay.vue';
import IgSplit from './ig/IgSplit.vue';
import IgTournamentRound from './ig/IgTournamentRound.vue';
import IgStadium from './ig/IgStadium.vue';
import IgMotw from './ig/IgMotw.vue';
import IgFest from './ig/IgFest.vue';
import IgFestPhoto from './ig/IgFestPhoto.vue';
import IgFestPost from './ig/IgFestPost.vue';
import IgFestSchedule from './ig/IgFestSchedule.vue';
import IgTeamPath from './ig/IgTeamPath.vue';
import IgFestMotd from './ig/IgFestMotd.vue';

const TEMPLATE_COMPONENTS = {
  overlay: IgOverlay,
  split: IgSplit,
  'tournament-round': IgTournamentRound,
  stadium: IgStadium,
  // SB-1010. Listed last so it is the rightmost option in the picker, and
  // only auto-selected when the share was launched from the MOTW strip.
  motw: IgMotw,
  // SB-1883. 1080×1920 Story, offered only for MLS NEXT Fest matches.
  fest: IgFest,
  // SB-1893. The rest of the Fest family: a photo Story and a square post.
  'fest-photo': IgFestPhoto,
  'fest-post': IgFestPost,
  'fest-schedule': IgFestSchedule,
  'fest-schedule-story': IgFestSchedule,
  'team-path': IgTeamPath,
  'team-path-story': IgTeamPath,
  // SB-1930. Offered only when the Fest match is a Match of the Day pick.
  'fest-motd': IgFestMotd,
};

export const SHARE_CARD_TEMPLATES = Object.keys(TEMPLATE_COMPONENTS);

export default {
  name: 'IgShareCard',
  components: {
    IgOverlay,
    IgSplit,
    IgTournamentRound,
    IgStadium,
    IgMotw,
    IgFest,
    IgFestPhoto,
    IgFestPost,
    IgFestSchedule,
    IgTeamPath,
    IgFestMotd,
  },
  props: {
    match: { type: Object, required: true },
    photoSrc: { type: String, default: null },
    photoIsCrossOrigin: { type: Boolean, default: false },
    events: { type: Array, default: () => [] },
    mode: {
      type: String,
      required: true,
      validator: v => ['preview', 'result'].includes(v),
    },
    template: {
      type: String,
      default: 'overlay',
      validator: v => SHARE_CARD_TEMPLATES.includes(v),
    },
    // SB-659: which team's colors drive the accent. 'auto' keeps the
    // home-then-away-then-MT resolution.
    accentPreference: {
      type: String,
      default: 'auto',
      validator: v => ['auto', 'home', 'away', 'mt'].includes(v),
    },
    // The MOTW editorial line. Only the motw template renders it; the others
    // ignore it, which is why it rides as a prop rather than forcing every
    // template to know about the feature.
    blurb: { type: String, default: null },
    weekNumber: { type: Number, default: null },
    // SB-1883: GET /api/matches/{id}/matchup, for the fest template's stat
    // panels. Null while loading or when it failed.
    matchup: { type: Object, default: null },
    // SB-1917: the Fest Team Schedule data, built by the share modal.
    schedule: { type: Object, default: null },
    // SB-1918: the Team's Path data, built by the share modal.
    path: { type: Object, default: null },
    // SB-1930: the Match of the Day pick, from GET /api/tournaments/{id}/motd.
    motd: { type: Object, default: null },
    // SB-2097: the goal a live goal Story names (fest only).
    goalEventId: { type: Number, default: null },
  },
  setup(props) {
    const inner = ref(null);
    // `root` mirrors the inner template's root <div>. The IgShareModal
    // grabs this for html2canvas. Re-evaluated whenever the template
    // changes (component swap unmounts the old, mounts the new).
    const root = ref(null);

    const updateRoot = () => {
      root.value = inner.value?.root || null;
    };
    watch(inner, updateRoot, { flush: 'post' });
    watch(
      () => props.template,
      () => {
        // After Vue swaps the component, the new ref isn't bound yet —
        // wait a tick for the post-flush watcher above to fire.
      }
    );

    const currentTemplate = computed(
      () => TEMPLATE_COMPONENTS[props.template] || IgOverlay
    );

    const isSchedule = computed(() =>
      props.template.startsWith('fest-schedule')
    );
    const isPath = computed(() => props.template.startsWith('team-path'));
    const isMotd = computed(() => props.template === 'fest-motd');
    const cardFormat = computed(() =>
      props.template.endsWith('-story') ? 'story' : 'post'
    );
    return {
      inner,
      root,
      currentTemplate,
      isSchedule,
      isPath,
      isMotd,
      cardFormat,
    };
  },
};
</script>
