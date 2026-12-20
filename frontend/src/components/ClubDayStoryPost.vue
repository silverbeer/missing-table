<template>
  <!-- The Club Day Story card (SB-2085), through SB-2019's day post. -->
  <StoryPost
    id="club-day-post"
    :path="`/api/tournaments/${tournamentId}/instagram-day`"
    :query="{ club_id: clubId, date }"
    :offers="offers"
    :body="body"
  />
</template>

<script setup>
import StoryPost from './ig/StoryPost.vue';

const TEMPLATE = 'club-day-story';

const props = defineProps({
  tournamentId: { type: Number, required: true },
  clubId: { type: Number, required: true },
  date: { type: String, required: true },
});

// Only a day whose post includes the Story card shown above.
const offers = data =>
  (data?.available ?? false) &&
  (data.stories || []).some(s => s.template === TEMPLATE);

const body = () =>
  JSON.stringify({
    club_id: props.clubId,
    date: props.date,
    templates: [TEMPLATE],
  });
</script>
