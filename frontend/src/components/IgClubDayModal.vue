<template>
  <!--
    Club Day share (SB-1953): one club's day at a tournament. Two 4:5 post
    designs (SB-2034): the dusk Team Schedule card (IgFestSchedule, SB-1917)
    and the light Fixtures card (IgClubDayFixtures); and the dusk card as a
    9:16 Story (SB-2085). All preview before a ball is kicked, run a record
    mid-day and recap once every match is in. An admin can post the Story
    straight to Instagram, as with the Match of the Day (SB-2082).
  -->
  <CardShareDialog
    v-if="open"
    id="club-day"
    v-slot="{ design }"
    :designs="DESIGNS"
    :card-props="cardProps"
    :file-name="fileName"
    @close="$emit('close')"
  >
    <ClubDayStoryPost
      v-if="design.format === 'story' && tournamentId && clubId && date"
      :tournament-id="tournamentId"
      :club-id="clubId"
      :date="date"
    />
  </CardShareDialog>
</template>

<script setup>
import { computed } from 'vue';
import CardShareDialog from './ig/CardShareDialog.vue';
import IgFestSchedule from './ig/IgFestSchedule.vue';
import IgClubDayFixtures from './ig/IgClubDayFixtures.vue';
import ClubDayStoryPost from './ClubDayStoryPost.vue';

const props = defineProps({
  open: { type: Boolean, default: false },
  // clubDaySchedule(...) from utils/clubDay.
  schedule: { type: Object, required: true },
  fileName: { type: String, default: 'club-day.png' },
  // For posting the Story (SB-2085); without them there is no Post button.
  tournamentId: { type: Number, default: null },
  clubId: { type: Number, default: null },
  date: { type: String, default: null },
});
defineEmits(['close']);

const cardProps = computed(() => ({ schedule: props.schedule }));

// The Story is what the club-day-story template draws, and so what an admin's
// Post sends.
const DESIGNS = [
  {
    key: 'dusk',
    label: 'Fest dusk',
    component: IgFestSchedule,
    background: '#1c1226',
    format: 'post',
  },
  {
    key: 'fixtures',
    label: 'Fixtures',
    component: IgClubDayFixtures,
    background: '#f7f3ea',
    format: 'post',
  },
  {
    key: 'story',
    label: 'Story',
    component: IgFestSchedule,
    background: '#1c1226',
    format: 'story',
  },
];
</script>
