<template>
  <!--
    Any match card, exactly as drawn in the share modal, photo and all
    (SB-2106). The modal hands over the PNG it draws for Download (`capture`),
    so what posts is what is previewed. The API refuses the same card twice in
    ten minutes.
  -->
  <StoryPost
    id="ig-story-post"
    :path="`/api/matches/${matchId}/instagram-story/image`"
    :query="{ template }"
    :body="body"
    :disabled="disabled"
  />
</template>

<script setup>
import StoryPost from './ig/StoryPost.vue';

const props = defineProps({
  matchId: { type: Number, required: true },
  // The modal's card ("fest-photo", "stadium", ...): keys the repeat guard.
  template: { type: String, required: true },
  // Draws the card as shown; resolves to a PNG Blob.
  capture: { type: Function, required: true },
  // The card is not ready to draw (a team card still loading).
  disabled: { type: Boolean, default: false },
});

const body = async () => {
  const { template } = props;
  const blob = await props.capture();
  if (!blob) throw new Error('The card could not be drawn. Try again.');
  const form = new FormData();
  form.append('template', template);
  form.append('file', blob, `${template}.png`);
  return form;
};
</script>
