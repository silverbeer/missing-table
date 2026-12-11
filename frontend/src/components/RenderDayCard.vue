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
      fest-conference-all-story  that side's team's conference, lit in its
                             league's table across every age group
                             (SB-2103)
      fest-conference-day-story  that side's team's conference, at that
                             match's age group, stage and day: every match,
                             as a schedule (mode preview) or results (mode
                             result) Story (SB-2102)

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
  <div v-else-if="conferenceDay" data-testid="ig-capture-card" class="day-card">
    <IgFestConferenceDay :card="conferenceDay" />
  </div>
</template>

<script setup>
import { nextTick, ref } from 'vue';
import IgFestSchedule from './ig/IgFestSchedule.vue';
import IgFestConference from './ig/IgFestConference.vue';
import IgBracket from './ig/IgBracket.vue';
import IgFestConferenceDay from './ig/IgFestConferenceDay.vue';
import { conferenceDayCard } from '../utils/festConferenceDay';
import { matchStage } from '../utils/tournamentStages';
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
  // preview or result: the conference day's schedule or results (SB-2102).
  mode: { type: String, default: null },
  // YYYY-MM-DD: a conference table as it stood after that day (SB-2112).
  through: { type: String, default: null },
});
const emit = defineEmits(['render-state']);

const schedule = ref(null);
const conference = ref(null);
const bracket = ref(null);
const conferenceDay = ref(null);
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
  if (props.through) sq.set('through', props.through);
  const standings = await api(
    `/api/tournaments/${m.tournament_id}/conference-standings?${sq}`
  );
  const age = m.age_group_name;
  const card = conferenceCard(standings, {
    ageGroup: age && age !== 'Unknown' ? age : null,
    league,
    through: props.through,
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

// The side's conference and league at the match's age (SB-2102), from the
// team's own matches, which carry them.
const sideConference = async m => {
  const teamId = m[`${props.side}_team_id`];
  if (!teamId || !m.age_group_id) return null;
  const tq = new URLSearchParams({
    team_id: String(teamId),
    age_group_id: String(m.age_group_id),
    limit: '50',
  });
  const own = await api(`/api/tournaments/${m.tournament_id}/matches?${tq}`);
  const row = (own?.matches || []).find(x => x.id === m.id);
  const id = row?.[`${props.side}_team_conference_ids`]?.[0];
  const league = row?.[`${props.side}_team_league`];
  return id && league ? { id, league } : null;
};

const loadConferenceAll = async m => {
  const conf = await sideConference(m);
  if (!conf) return fail('no-conference');
  const league = conf.league.toLowerCase();
  const sq = new URLSearchParams({ league });
  if (props.through) sq.set('through', props.through);
  const standings = await api(
    `/api/tournaments/${m.tournament_id}/conference-standings?${sq}`
  );
  const card = conferenceCard(standings, {
    ageGroup: null,
    allAges: true,
    league,
    conferenceId: conf.id,
    through: props.through,
  });
  if (!card) return fail('no-conference');
  conference.value = card;
  return ready();
};

const loadConferenceDay = async m => {
  const teamId = m[`${props.side}_team_id`];
  if (!teamId) return fail('no-team');
  const day = String(m.match_date || '').slice(0, 10);
  const stage = matchStage(m)?.key;
  if (!day || !stage || !m.age_group_id) return fail('no-day');
  // The team's own matches carry its conference at this age (SB-2102).
  const tq = new URLSearchParams({
    team_id: String(teamId),
    age_group_id: String(m.age_group_id),
    on_date: day,
    limit: '50',
  });
  const own = await api(`/api/tournaments/${m.tournament_id}/matches?${tq}`);
  const row = (own?.matches || []).find(x => x.id === m.id);
  const conferenceId = row?.[`${props.side}_team_conference_ids`]?.[0];
  const league = row?.[`${props.side}_team_league`];
  if (!conferenceId || !league) return fail('no-conference');
  const sq = new URLSearchParams({
    league: league.toLowerCase(),
    age_group_id: String(m.age_group_id),
  });
  const standings = await api(
    `/api/tournaments/${m.tournament_id}/conference-standings?${sq}`
  );
  const name = (standings?.conferences || []).find(
    c => c.id === conferenceId
  )?.name;
  const q = new URLSearchParams({
    age_group_id: String(m.age_group_id),
    stage,
    conference_id: String(conferenceId),
    on_date: day,
    limit: '100',
  });
  const data = await api(`/api/tournaments/${m.tournament_id}/matches?${q}`);
  const card = conferenceDayCard(data?.matches, {
    conference: { id: conferenceId, name: name || null },
    league,
    anchor: m,
    mode: props.mode === 'result' ? 'result' : 'preview',
  });
  if (!card) return fail('no-matches');
  conferenceDay.value = card;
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
    if (props.template === 'fest-conference-all-story')
      return await loadConferenceAll(m);
    if (props.template === 'fest-conference-day-story')
      return await loadConferenceDay(m);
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
