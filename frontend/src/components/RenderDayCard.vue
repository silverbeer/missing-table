<template>
  <!--
    The render page's day cards (SB-2019), keyed like every other card by a
    match and a side, so the card-renderer's request stays one shape:

      club-day-story         that side's club, on that match's day: the Club
                             Day card (SB-1953) as a 9:16 Story
      fest-conference-story  that side's team's league at that age group:
                             the conference table (SB-1971) as a Story
      bracket-story          that match's knockout bracket (its age group
                             and tournament_group): the bracket card
                             (SB-2088) as a Story

    Emits render-state like IgShareModal: 'ready', or 'error:<reason>'.
  -->
  <div v-if="schedule" data-testid="ig-capture-card" class="day-card">
    <IgFestSchedule :schedule="schedule" format="story" />
  </div>
  <div v-else-if="conference" data-testid="ig-capture-card" class="day-card">
    <IgFestConference :card="conference" />
  </div>
  <div v-else-if="bracket" data-testid="ig-capture-card" class="day-card">
    <IgBracket :card="bracket" format="story" />
  </div>
</template>

<script setup>
import { nextTick, ref } from 'vue';
import IgFestSchedule from './ig/IgFestSchedule.vue';
import IgFestConference from './ig/IgFestConference.vue';
import IgBracket from './ig/IgBracket.vue';
import { bracketCard } from '../utils/bracketLayout';
import { getApiBaseUrl } from '../config/api';
import { useAuthStore } from '../stores/auth';
import { clubDayRows, clubDaySchedule } from '../utils/clubDay';
import {
  conferenceCard,
  conferenceLeagueOf,
} from '../utils/festConferenceCard';

const props = defineProps({
  template: { type: String, required: true },
  match: { type: Object, required: true },
  side: { type: String, default: 'home' },
});
const emit = defineEmits(['render-state']);

const schedule = ref(null);
const conference = ref(null);
const bracket = ref(null);
const authStore = useAuthStore();
const api = path => authStore.apiRequest(`${getApiBaseUrl()}${path}`);

const fail = reason => emit('render-state', `error:${reason}`);
const ready = async () => {
  await nextTick();
  emit('render-state', 'ready');
};

const loadClubDay = async m => {
  const club = m[`${props.side}_team_club`];
  if (!club?.id) return fail('no-club');
  const day = String(m.match_date || '').slice(0, 10);
  if (!day) return fail('no-day');
  const q = new URLSearchParams({
    club_id: String(club.id),
    on_date: day,
    limit: '500',
  });
  const data = await api(`/api/tournaments/${m.tournament_id}/matches?${q}`);
  const rows = clubDayRows(data?.matches, club.id, m.tournament_location);
  if (!rows.length) return fail('no-matches');
  schedule.value = clubDaySchedule(rows, club, day);
  return ready();
};

const loadConference = async m => {
  const teamId = m[`${props.side}_team_id`];
  if (!teamId) return fail('no-team');
  const q = new URLSearchParams({ team_id: String(teamId), limit: '50' });
  const data = await api(`/api/tournaments/${m.tournament_id}/matches?${q}`);
  const league = conferenceLeagueOf(data?.matches, teamId);
  if (!league) return fail('no-conference');
  const sq = new URLSearchParams({ league, team_id: String(teamId) });
  if (m.age_group_id) sq.set('age_group_id', String(m.age_group_id));
  const standings = await api(
    `/api/tournaments/${m.tournament_id}/conference-standings?${sq}`
  );
  const age = m.age_group_name;
  const card = conferenceCard(standings, {
    ageGroup: age && age !== 'Unknown' ? age : null,
    league,
  });
  if (!card) return fail('no-conference');
  conference.value = card;
  return ready();
};

const loadBracket = async m => {
  if (!m.tournament_group || !m.age_group_id) return fail('no-bracket');
  const q = new URLSearchParams({
    age_group_id: String(m.age_group_id),
    group: m.tournament_group,
    // A bracket is at most 31 matches; one page holds it whole.
    limit: '200',
  });
  const data = await api(`/api/tournaments/${m.tournament_id}/matches?${q}`);
  const card = bracketCard(data?.matches, {
    tournamentName: m.tournament_name,
    ageGroup: m.age_group_name,
    group: m.tournament_group,
  });
  if (!card) return fail('no-bracket');
  bracket.value = card;
  return ready();
};

const load = async () => {
  const m = props.match;
  if (!m?.tournament_id) return fail('not-a-tournament-match');
  try {
    if (props.template === 'club-day-story') return await loadClubDay(m);
    if (props.template === 'fest-conference-story')
      return await loadConference(m);
    if (props.template === 'bracket-story') return await loadBracket(m);
    return fail('bad-template');
  } catch {
    return fail('load');
  }
};
load();
</script>

<style scoped>
.day-card {
  display: inline-block;
}
</style>
