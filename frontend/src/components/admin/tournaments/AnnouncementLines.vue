<template>
  <fieldset data-testid="tournament-announcements">
    <legend class="mb-1 text-sm font-semibold">
      Announcements
      <span class="font-normal text-fg-muted"
        >({{ list.length }}/{{ ANNOUNCEMENT_MAX_LINES }})</span
      >
    </legend>
    <div class="space-y-2">
      <div
        v-for="(line, index) in list"
        :key="index"
        class="flex items-center gap-2"
      >
        <AppInput
          :model-value="line"
          :maxlength="ANNOUNCEMENT_MAX"
          :placeholder="
            index === 0 ? 'e.g. Every MLS NEXT Fest match scored' : ''
          "
          :aria-label="`Announcement ${index + 1}`"
          aria-describedby="tournament-announcement-help"
          data-testid="tournament-announcement-input"
          @update:model-value="
            list = list.map((l, i) => (i === index ? $event : l))
          "
        />
        <span
          class="shrink-0 text-xs tabular-nums text-fg-muted"
          data-testid="tournament-announcement-count"
          >{{ line.length }}/{{ ANNOUNCEMENT_MAX }}</span
        >
        <AppButton
          variant="quiet"
          :aria-label="`Remove announcement ${index + 1}`"
          data-testid="tournament-announcement-remove"
          @click="remove(index)"
          >Remove</AppButton
        >
      </div>
    </div>
    <AppButton
      v-if="list.length < ANNOUNCEMENT_MAX_LINES"
      variant="quiet"
      class="-ml-2"
      data-testid="tournament-announcement-add"
      @click="list = [...list, '']"
      >+ Add announcement</AppButton
    >
    <p id="tournament-announcement-help" class="text-xs text-fg-muted">
      Shown on the tournament card and banner, one per page load, chosen at
      random. Remove them all for none.
    </p>
  </fieldset>
</template>

<script setup>
import AppButton from '@/components/ui/AppButton.vue';
import AppInput from '@/components/ui/AppInput.vue';
import {
  ANNOUNCEMENT_MAX,
  ANNOUNCEMENT_MAX_LINES,
} from '@/utils/adminTournaments';

/** A tournament's announcements, one per box (SB-1973). `v-model` is the list. */
const list = defineModel({ type: Array, required: true });
const remove = index => {
  const left = list.value.filter((_, i) => i !== index);
  list.value = left.length ? left : [''];
};
</script>
