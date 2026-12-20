<template>
  <!-- The bracket Story card (SB-2088). -->
  <StoryPost
    id="bracket-post"
    :path="`/api/tournaments/${tournamentId}/instagram-bracket`"
    :query="{ age_group_id: ageGroupId, group }"
    :body="body"
  />
</template>

<script setup>
import StoryPost from './ig/StoryPost.vue';

const props = defineProps({
  tournamentId: { type: Number, required: true },
  ageGroupId: { type: Number, required: true },
  group: { type: String, required: true },
});

const body = () =>
  JSON.stringify({ age_group_id: props.ageGroupId, group: props.group });
</script>
