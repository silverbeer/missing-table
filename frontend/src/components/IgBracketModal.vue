<template>
  <!--
    Bracket share (SB-2088): one knockout bracket of a tournament, as a
    9:16 Story or a 4:5 post. An admin can post the Story straight to
    Instagram, as with Club Day (SB-2085).
  -->
  <CardShareDialog
    v-if="open"
    id="bracket"
    v-slot="{ design }"
    :subject="subject"
    :designs="DESIGNS"
    :card-props="cardProps"
    :file-name="fileName"
    @close="$emit('close')"
  >
    <BracketStoryPost
      v-if="design.format === 'story' && tournamentId && ageGroupId && group"
      :tournament-id="tournamentId"
      :age-group-id="ageGroupId"
      :group="group"
    />
  </CardShareDialog>
</template>

<script setup>
import { computed } from 'vue';
import CardShareDialog from './ig/CardShareDialog.vue';
import IgBracket from './ig/IgBracket.vue';
import BracketStoryPost from './BracketStoryPost.vue';

const props = defineProps({
  open: { type: Boolean, default: false },
  // bracketCard(...) from utils/bracketLayout.
  card: { type: Object, required: true },
  // "U16 · GA Cup Qualifier Bracket C", under the heading.
  subject: { type: String, default: null },
  fileName: { type: String, default: 'bracket.png' },
  // For posting the Story; without them there is no Post button.
  tournamentId: { type: Number, default: null },
  ageGroupId: { type: Number, default: null },
  group: { type: String, default: null },
});
defineEmits(['close']);

const cardProps = computed(() => ({ card: props.card }));

// The Story first: it is what an admin can post.
const DESIGNS = [
  {
    key: 'story',
    label: 'Story',
    component: IgBracket,
    background: '#1c1226',
    format: 'story',
  },
  {
    key: 'post',
    label: 'Post',
    component: IgBracket,
    background: '#1c1226',
    format: 'post',
  },
];
</script>
