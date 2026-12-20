<template>
  <ModalOverlay
    v-if="showEditor"
    label="Customize Profile"
    max-width="max-w-[1000px]"
    @close="editor.cancel()"
  >
    <PlayerProfileEditor
      ref="editor"
      @close="showEditor = false"
      @saved="showEditor = false"
    />
  </ModalOverlay>
  <EditPlayerDialog v-if="editing" @close="editing = false" />

  <div class="mx-auto max-w-[1000px] text-fg sm:p-5">
    <h1 class="mb-6 text-2xl font-bold">Player Dashboard</h1>

    <ProfileHero
      :name="name"
      :picture="profilePhoto(profile)"
      picture-alt="Profile photo"
      photo
      :badges="badges"
    >
      <p
        v-if="team"
        class="flex flex-wrap items-center justify-center gap-2 md:justify-start"
      >
        <ClubLogo :logo-url="team.club?.logo_url" :name="team.name" size="xs" />
        <span>{{ teamLine }}</span>
      </p>
      <p v-else class="italic opacity-80">Not assigned to a team</p>
      <p v-if="profile?.hometown" class="text-sm opacity-90">
        📍 {{ profile.hometown }}
      </p>
      <div
        v-if="links.length"
        class="flex justify-center gap-3 md:justify-start"
      >
        <a
          v-for="link in links"
          :key="link.name"
          :href="link.href"
          target="_blank"
          rel="noopener noreferrer"
          :aria-label="link.label"
        >
          <SocialIcon :name="link.name" />
        </a>
      </div>
      <template #actions>
        <HeroButton primary @click="showEditor = true">
          Customize Photo
        </HeroButton>
        <HeroButton @click="editing = true">Edit Info</HeroButton>
      </template>
    </ProfileHero>

    <template v-if="team">
      <div class="grid md:grid-cols-2 md:gap-5">
        <ProfileSection title="My Photos">
          <PhotoCarousel v-if="photos.length" :photos="photos" />
          <EmptyState v-else title="No photos yet">
            <template #actions>
              <AppButton variant="primary" @click="showEditor = true">
                Add Photos
              </AppButton>
            </template>
          </EmptyState>
        </ProfileSection>

        <ProfileSection title="Team History">
          <EmptyState v-if="!history" role="status">Loading...</EmptyState>
          <EmptyState v-else-if="!history.length">
            No history recorded yet
          </EmptyState>
          <TeamHistory v-else :history="history" />
        </ProfileSection>
      </div>

      <ProfileSection title="My Stats">
        <div
          v-if="stats"
          class="grid grid-cols-2 gap-4 sm:grid-cols-4"
          data-testid="my-stats"
        >
          <StatTile label="Appearances" :value="stats.games_played" />
          <StatTile label="Starts" :value="stats.games_started" />
          <StatTile label="Minutes" :value="stats.total_minutes" />
          <StatTile label="Goals" :value="stats.total_goals" highlight />
        </div>
        <EmptyState v-else title="No individual stats available yet.">
          Stats are tracked when you're in the team's squad and participate in
          matches.
        </EmptyState>
      </ProfileSection>

      <ProfileSection title="Team Season Record">
        <!-- The history says which age group and season to count. -->
        <TeamRecord
          v-if="history"
          :team-id="team.id"
          :age-group-id="current?.age_group_id"
          :season-id="current?.season_id"
        />
      </ProfileSection>
    </template>

    <EmptyState v-else title="Join a Team" class="mb-6">
      Contact a team manager or administrator to get assigned to a team.
    </EmptyState>

    <TeamChannelsCard />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import {
  parsePositions,
  playerPhotos,
  profilePhoto,
  socialLinks,
} from '@/utils/playerProfile';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import TeamChannelsCard from '@/components/notifications/TeamChannelsCard.vue';
import AppButton from '@/components/ui/AppButton.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import ModalOverlay from '@/components/ui/ModalOverlay.vue';
import EditPlayerDialog from './EditPlayerDialog.vue';
import HeroButton from './HeroButton.vue';
import PhotoCarousel from './PhotoCarousel.vue';
import PlayerProfileEditor from './PlayerProfileEditor.vue';
import ProfileHero from './ProfileHero.vue';
import ProfileSection from './ProfileSection.vue';
import SocialIcon from './SocialIcon.vue';
import StatTile from './StatTile.vue';
import TeamHistory from './TeamHistory.vue';
import TeamRecord from './TeamRecord.vue';

// ProfileRouter listens for things only some roles' profiles do.
defineOptions({ inheritAttrs: false });

const authStore = useAuthStore();
const history = ref(null); // null until loaded
const stats = ref(null); // null: nobody recorded any
const showEditor = ref(false);
const editor = ref(null);
const editing = ref(false);

const profile = computed(() => authStore.state.profile);
const team = computed(() => profile.value?.team || null);
const current = computed(() => history.value?.find(h => h.is_current) || null);
const photos = computed(() => playerPhotos(profile.value));
const links = computed(() => socialLinks(profile.value));

const name = computed(
  () =>
    [profile.value?.first_name, profile.value?.last_name]
      .filter(Boolean)
      .join(' ') ||
    profile.value?.display_name ||
    'Player'
);
const badges = computed(() =>
  [
    profile.value?.player_number && `#${profile.value.player_number}`,
    parsePositions(profile.value?.positions)[0],
  ].filter(Boolean)
);
const teamLine = computed(() =>
  [
    team.value.name,
    current.value?.age_group?.name,
    team.value.league?.name,
    team.value.division?.name,
  ]
    .filter(Boolean)
    .join(' • ')
);

const get = path => authStore.apiRequest(`${getApiBaseUrl()}/api/${path}`);

onMounted(async () => {
  try {
    history.value = (await get('auth/profile/history'))?.history || [];
  } catch (error) {
    console.error('Error fetching player history:', error);
    history.value = [];
  }
  if (!team.value || !current.value?.season_id) return;
  try {
    const mine = await get(
      `me/player-stats?season_id=${current.value.season_id}`
    );
    // Linked to the squad but never in a recorded match: not tracked, not 0.
    if (mine?.linked && mine.stats?.games_played) stats.value = mine.stats;
  } catch (error) {
    console.error('Error fetching individual stats:', error);
  }
});
</script>
