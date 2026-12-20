<template>
  <article
    class="flex flex-col overflow-hidden rounded-xl border border-line bg-card"
  >
    <header
      class="flex items-center gap-3 border-b-4 px-4 py-3"
      :style="{
        backgroundColor: kit.base,
        color: kit.ink,
        borderColor: kit.trim,
      }"
    >
      <ClubLogo :logo-url="club.logo_url" :name="club.name" size="md" />
      <div class="min-w-0">
        <h3 class="text-lg font-bold leading-tight">{{ club.name }}</h3>
        <p class="text-sm">{{ club.city }}</p>
      </div>
    </header>

    <div class="flex-1 px-4 py-3 text-sm text-fg">
      <StatusBadge v-if="club.pro_academy" tone="warning" class="mb-2"
        >★ PRO ACADEMY</StatusBadge
      >
      <div class="flex items-center justify-between gap-2">
        <span class="text-fg-muted"
          >Teams: <strong class="text-fg">{{ club.team_count ?? '—' }}</strong>
        </span>
        <AppButton variant="quiet" :aria-expanded="open" @click="toggle">{{
          open ? 'Hide teams' : 'Show teams'
        }}</AppButton>
      </div>

      <template v-if="open">
        <p v-if="loading" class="text-fg-muted">Loading teams...</p>
        <AppNotice v-else-if="error"
          >{{ error }}
          <AppButton variant="quiet" class="text-inherit!" @click="load"
            >Try again</AppButton
          ></AppNotice
        >
        <p v-else-if="!teams.length" class="italic text-fg-muted">
          No teams in this club yet
        </p>
        <ul v-else class="divide-y divide-line">
          <li v-for="team in teams" :key="team.id" class="py-2">
            <span class="font-semibold">{{ team.name }}</span>
            <span class="ml-2 inline-flex flex-wrap gap-1">
              <StatusBadge
                v-for="league in leaguesOf(team)"
                :key="league"
                tone="info"
                >{{ league }}</StatusBadge
              >
            </span>
          </li>
        </ul>
      </template>
    </div>

    <footer class="flex justify-end gap-1 border-t border-line px-2">
      <AppButton variant="quiet" @click="$emit('edit')">View Details</AppButton>
      <AppButton variant="quiet" @click="$emit('delete')">Delete</AppButton>
    </footer>
  </article>
</template>

<script setup>
import { computed, ref } from 'vue';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { brandedKit, defaultKit } from '@/utils/clubKit';

/** One club in the admin list (SB-2253), in its colours; its teams on demand. */
const props = defineProps({ club: { type: Object, required: true } });
defineEmits(['edit', 'delete']);

const authStore = useAuthStore();
const kit = computed(() => brandedKit(props.club) || defaultKit());

const open = ref(false);
const teams = ref(null);
const loading = ref(false);
const error = ref('');

const load = async () => {
  loading.value = true;
  error.value = '';
  try {
    teams.value =
      (await authStore.apiRequest(
        `${getApiBaseUrl()}/api/clubs/${props.club.id}/teams?include_stats=false`
      )) || [];
  } catch (err) {
    error.value = err.message || 'Failed to load club teams';
  } finally {
    loading.value = false;
  }
};

const toggle = () => {
  open.value = !open.value;
  if (open.value && !teams.value) load();
};

const leaguesOf = team => [
  ...new Set(
    [team.league_name, ...(team.mapping_league_names || [])].filter(Boolean)
  ),
];
</script>
