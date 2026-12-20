<template>
  <ModalOverlay
    label="Chat channel setup guide"
    max-width="max-w-3xl"
    @close="$emit('close')"
  >
    <div class="p-5 text-sm text-fg" data-testid="channel-guide">
      <h2 class="mb-3 pr-10 text-lg font-bold">Chat channel setup guide</h2>
      <AppSegmented
        v-model="tab"
        :options="tabs"
        label="Part of the guide"
        class="mb-4"
      />

      <section v-if="tab === 'start'" data-testid="guide-start">
        <p class="mb-3">{{ START.lead }}</p>
        <div class="grid gap-2.5 sm:grid-cols-2">
          <button
            v-for="d in START.decisions"
            :key="d.tab"
            type="button"
            class="flex flex-col rounded-xl border border-line bg-card px-3.5 py-3 text-left transition-colors hover:border-fg-muted focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-400"
            :data-testid="`guide-decision-${d.tab}`"
            @click="go(d.tab, d.platform)"
          >
            <span class="block text-xs uppercase tracking-wide text-fg-muted">{{
              d.who
            }}</span>
            <span class="block text-xl font-bold">{{ d.pick }}</span>
            <span class="block text-[13px]">{{ d.why }}</span>
          </button>
        </div>
        <p class="mb-1 mt-3" data-testid="guide-both">{{ START.both }}</p>
        <p class="text-fg-muted">{{ START.example }}</p>

        <h3 :class="HEADING">Then set up</h3>
        <ol :class="STEPS">
          <li v-for="n in START.next" :key="n.tab">
            <button
              type="button"
              class="font-semibold underline hover:no-underline"
              @click="go(n.tab)"
            >
              {{ tabLabel(n.tab) }}
            </button>
            — {{ n.text }}
          </li>
        </ol>

        <details class="mt-4" data-testid="guide-good-to-know">
          <summary class="cursor-pointer font-bold">Good to know</summary>
          <ul class="ml-5 mt-1.5 list-disc space-y-1">
            <li v-for="(line, i) in START.goodToKnow" :key="i">{{ line }}</li>
          </ul>
        </details>
      </section>

      <!-- One channel type, per platform -->
      <section v-else :data-testid="`guide-${tab}`">
        <div
          class="mb-3 flex flex-wrap gap-2"
          role="group"
          aria-label="Platform"
        >
          <AppChip
            v-for="p in PLATFORMS"
            :key="p.id"
            :selected="platform === p.id"
            :data-testid="`guide-platform-${p.id}`"
            @click="platform = p.id"
          >
            {{ p.label }}
          </AppChip>
        </div>

        <p class="font-medium" data-testid="guide-summary">
          {{ entry.summary }}
        </p>

        <AppButton
          v-if="entry.unavailable"
          class="mt-2.5"
          data-testid="guide-use-discord"
          @click="platform = 'discord'"
        >
          Show the Discord steps
        </AppButton>

        <template v-else>
          <h3 :class="HEADING">1. Create the channels</h3>
          <div
            v-for="(c, ci) in entry.channels"
            :key="ci"
            :data-testid="`guide-channel-${ci}`"
          >
            <h4 class="mb-1 mt-2.5 text-[13px] font-semibold text-fg-muted">
              {{ c.title }}
            </h4>
            <ol :class="STEPS">
              <li v-for="(s, i) in c.steps" :key="i">{{ s }}</li>
            </ol>
          </div>

          <h3 :class="HEADING">2. Connect Missing Table</h3>
          <ol :class="STEPS">
            <li v-for="(s, i) in entry.connect" :key="i">{{ s }}</li>
          </ol>

          <h3 :class="HEADING">3. Make an invite link</h3>
          <ol :class="STEPS">
            <li v-for="(s, i) in entry.invite" :key="i">{{ s }}</li>
          </ol>

          <h3 :class="HEADING">4. Add them in Missing Table</h3>
          <ol :class="STEPS" data-testid="guide-register">
            <li v-for="(s, i) in registerSteps(tab)" :key="i">{{ s }}</li>
          </ol>

          <AppNotice
            v-if="entry.notes?.length"
            tone="warning"
            class="mt-4 space-y-1"
            data-testid="guide-notes"
          >
            <p v-for="(n, i) in entry.notes" :key="i">{{ n }}</p>
          </AppNotice>
        </template>
      </section>
    </div>
  </ModalOverlay>
</template>

<script setup>
/**
 * How a club manager sets up chat channels (SB-1672, SB-1673): Start here
 * picks a platform per audience; a tab per audience (fans, players) then
 * walks through its two channels on each platform. Words live in
 * channelGuide.js.
 */
import { computed, ref } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppChip from '@/components/ui/AppChip.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSegmented from '@/components/ui/AppSegmented.vue';
import ModalOverlay from '@/components/ui/ModalOverlay.vue';
import {
  GUIDE,
  PLATFORMS,
  START,
  TABS,
  registerSteps,
} from './channelGuide.js';

const HEADING = 'mb-1.5 mt-4 font-bold';
const STEPS = 'ml-5 list-decimal space-y-1';
const tabs = TABS.map(t => ({
  ...t,
  attrs: { 'data-testid': `guide-tab-${t.id}` },
}));

const props = defineProps({
  initialTab: { type: String, default: 'start' },
  initialPlatform: { type: String, default: 'slack' },
});
defineEmits(['close']);

const tab = ref(
  TABS.some(t => t.id === props.initialTab) ? props.initialTab : 'start'
);
const platform = ref(
  PLATFORMS.some(p => p.id === props.initialPlatform)
    ? props.initialPlatform
    : 'slack'
);

const entry = computed(() => GUIDE[tab.value]?.[platform.value] || {});

const tabLabel = id => TABS.find(t => t.id === id)?.label || id;

function go(nextTab, nextPlatform) {
  tab.value = nextTab;
  if (nextPlatform) platform.value = nextPlatform;
}
</script>
