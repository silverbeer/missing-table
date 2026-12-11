<template>
  <!--
    /render/card (SB-2006): one Instagram share card, full size at the top
    left, for the headless renderer (SB-2007) to screenshot. No app chrome.
    The card is the share modal's own, in render mode, so the PNG the phone
    apps share is the one the web shares.

    Signals for the renderer, on window:
      __MT_CARD_READY__  true once data, images and fonts are in
      __MT_CARD_ERROR__  why the card cannot be drawn, when it cannot
  -->
  <div class="render-card" data-render-root>
    <!-- SB-2019: a club's day and a conference table, keyed by a match. -->
    <RenderDayCard
      v-if="match && DAY_TEMPLATES.includes(query.template)"
      :template="query.template"
      :match="match"
      :side="query.side"
      :mode="query.mode"
      :through="query.through"
      @render-state="onState"
    />
    <IgShareModal
      v-else-if="match"
      :open="true"
      :match="match"
      :events="events"
      :render-template="query.template"
      :render-side="query.side"
      :render-mode="query.mode"
      :render-goal="query.goal"
      @render-state="onState"
    />
  </div>
</template>

<script setup>
import { nextTick, ref } from 'vue';
import IgShareModal from './IgShareModal.vue';
import RenderDayCard from './RenderDayCard.vue';
import { getApiBaseUrl } from '../config/api';
import { useAuthStore } from '../stores/auth';
import {
  DAY_TEMPLATES,
  backgroundImageUrls,
  imagesSettled,
  parseRenderQuery,
  preloadImage,
} from '../utils/renderCard';

const authStore = useAuthStore();
const query = parseRenderQuery(window.location.search);
const match = ref(null);
const events = ref([]);

const fail = reason => {
  window.__MT_CARD_ERROR__ = reason;
};

// Images and fonts after the data: the screenshot is taken the moment the
// ready flag goes up.
const settle = async () => {
  await nextTick();
  const root = document.querySelector('[data-testid="ig-capture-card"]');
  if (!root) return fail('no-card');
  const deadline = Date.now() + 10000;
  while (!imagesSettled(root) && Date.now() < deadline) {
    await new Promise(r => setTimeout(r, 50));
  }
  // Crests and photos are CSS backgrounds (SB-2015): load each, same deadline.
  const left = Math.max(0, deadline - Date.now());
  await Promise.race([
    Promise.all(backgroundImageUrls(root).map(url => preloadImage(url))),
    new Promise(r => setTimeout(r, left)),
  ]);
  if (document.fonts?.ready) await document.fonts.ready;
  window.__MT_CARD_READY__ = true;
};

let settled = false;
const onState = state => {
  if (state === 'ready' && !settled) {
    settled = true;
    settle();
  } else if (state?.startsWith('error:')) {
    fail(state.slice('error:'.length));
  }
};

const load = async () => {
  if (query.error) return fail(query.error);
  const base = getApiBaseUrl();
  try {
    match.value = await authStore.apiRequest(
      `${base}/api/matches/${query.matchId}`
    );
  } catch {
    return fail('match');
  }
  if (!match.value) return fail('match');
  try {
    events.value =
      (await authStore.apiRequest(
        `${base}/api/matches/${query.matchId}/live/events`
      )) || [];
  } catch {
    // No events is an ordinary match, as on the match page.
    events.value = [];
  }
};
load();
</script>

<style scoped>
.render-card {
  margin: 0;
  background: transparent;
}
</style>
