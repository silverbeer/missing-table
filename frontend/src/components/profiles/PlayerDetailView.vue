<template>
  <div class="mx-auto max-w-[800px] text-fg sm:p-5">
    <AppButton class="mb-5" @click="emit('back')">
      <span aria-hidden="true" class="mr-1">‹</span> Back to Team
    </AppButton>

    <EmptyState v-if="loading" role="status">
      Loading player profile...
    </EmptyState>
    <EmptyState v-else-if="error" :title="error" role="alert">
      <template #actions>
        <AppButton variant="primary" @click="load">Try Again</AppButton>
      </template>
    </EmptyState>

    <template v-else-if="player">
      <AppCard class="mb-6">
        <div
          class="flex flex-col items-center gap-6 sm:flex-row sm:items-start"
        >
          <div class="w-[200px] shrink-0">
            <PlayerPhotoOverlay
              :photo-url="player[`photo_${player.profile_photo_slot || 1}_url`]"
              :number="player.player_number"
              :position="positions[0]"
              :overlay-style="player.overlay_style || 'badge'"
              :primary-color="player.primary_color || undefined"
              :text-color="player.text_color || undefined"
              :accent-color="player.accent_color || undefined"
              :alt-text="`${player.display_name} profile photo`"
            />
          </div>
          <div class="w-full">
            <h1 class="mb-4 text-center text-2xl font-bold sm:text-left">
              {{ player.display_name || 'Player' }}
            </h1>
            <dl class="space-y-2">
              <div
                v-for="[label, value] in details"
                :key="label"
                class="flex justify-between gap-4 rounded-lg bg-surface-alt px-4 py-3"
              >
                <dt class="text-fg-muted">{{ label }}</dt>
                <dd class="font-semibold">{{ value }}</dd>
              </div>
            </dl>
          </div>
        </div>
      </AppCard>

      <ProfileSection v-if="links.length" title="Social Media">
        <div class="space-y-3">
          <a
            v-for="link in links"
            :key="link.name"
            :href="link.href"
            target="_blank"
            rel="noopener noreferrer"
            class="flex items-center gap-3 rounded-lg border border-line p-3 hover:bg-surface-alt"
          >
            <SocialIcon :name="link.name" />
            <span class="min-w-0 flex-1">
              <span class="block font-semibold">{{ link.label }}</span>
              <span class="block truncate text-sm text-fg-muted">
                @{{ link.handle }}
              </span>
            </span>
            <span aria-hidden="true" class="text-xl text-fg-muted">›</span>
          </a>
        </div>
      </ProfileSection>

      <ProfileSection v-if="matches.length" title="Recent Matches">
        <ul class="divide-y divide-line">
          <li
            v-for="match in matches"
            :key="match.id"
            class="flex flex-wrap items-center gap-x-4 gap-y-1 py-3 text-sm"
          >
            <span class="w-24 text-fg-muted">
              {{ longDate(match.match_date) }}
            </span>
            <span class="min-w-0 flex-1 basis-60 font-medium">
              {{ teamName(match, 'home') }}
              <strong class="mx-1 whitespace-nowrap tabular-nums">
                {{ match.home_score ?? '-' }} - {{ match.away_score ?? '-' }}
              </strong>
              {{ teamName(match, 'away') }}
            </span>
            <span v-if="match.status" class="text-xs capitalize text-fg-muted">
              {{ match.status }}
            </span>
          </li>
        </ul>
      </ProfileSection>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import { longDate } from '@/utils/matchSide';
import { parsePositions, socialLinks } from '@/utils/playerProfile';
import AppButton from '@/components/ui/AppButton.vue';
import AppCard from '@/components/ui/AppCard.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import PlayerPhotoOverlay from './PlayerPhotoOverlay.vue';
import ProfileSection from './ProfileSection.vue';
import SocialIcon from './SocialIcon.vue';

const props = defineProps({ playerId: { type: String, required: true } });
const emit = defineEmits(['back']);

const authStore = useAuthStore();
const loading = ref(true);
const error = ref(null);
const player = ref(null);
const matches = ref([]);

const positions = computed(() => parsePositions(player.value?.positions));
const links = computed(() => socialLinks(player.value));
const details = computed(() =>
  [
    ['Number', player.value.player_number && `#${player.value.player_number}`],
    [
      positions.value.length > 1 ? 'Positions' : 'Position',
      positions.value.join(', '),
    ],
    ['Team', player.value.team?.name],
  ].filter(([, value]) => value)
);
const teamName = (match, side) =>
  match[`${side}_team`]?.name || match[`${side}_team_name`] || 'TBD';

const wordError = status => {
  if (!status) return 'Unable to connect to server';
  if (status === 403) return 'You can only view profiles of your teammates';
  if (status === 404) return 'Player not found';
  return 'Failed to load player profile';
};

let request = 0;
const load = async () => {
  const mine = ++request;
  loading.value = true;
  error.value = null;
  try {
    const data = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/players/${props.playerId}/profile`
    );
    if (mine !== request) return;
    player.value = data.player;
    matches.value = data.recent_games || [];
  } catch (err) {
    if (mine !== request) return;
    console.error('Error fetching player profile:', err);
    error.value = wordError(err.status);
  } finally {
    if (mine === request) loading.value = false;
  }
};
watch(() => props.playerId, load, { immediate: true });
</script>
