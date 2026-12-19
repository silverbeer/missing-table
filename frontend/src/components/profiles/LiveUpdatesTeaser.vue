<template>
  <a
    v-if="hasAssignment"
    href="#"
    @click.prevent="scroll"
    :class="['live-updates-teaser', variant]"
  >
    📡 Want live match updates? →
  </a>
</template>

<script>
import { computed } from 'vue';
import { useAuthStore } from '@/stores/auth';

export default {
  name: 'LiveUpdatesTeaser',
  props: {
    // 'hero' = on a hero card, in its text colour  |  'light' = blue link on light bg
    variant: { type: String, default: 'light' },
  },
  setup() {
    const authStore = useAuthStore();

    const hasAssignment = computed(
      () =>
        !!(authStore.state.profile?.team_id || authStore.state.profile?.club_id)
    );

    const scroll = () => {
      document
        .getElementById('team-channels')
        ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    };

    return { hasAssignment, scroll };
  },
};
</script>

<style scoped>
.live-updates-teaser {
  display: inline-block;
  font-size: 13px;
  text-decoration: none;
  cursor: pointer;
  transition:
    color 0.15s,
    border-color 0.15s;
}

/* On a hero card, in its club's ink */
.live-updates-teaser.hero {
  color: inherit;
  opacity: 0.85;
  border-bottom: 1px dashed currentColor;
}
.live-updates-teaser.hero:hover {
  opacity: 1;
}

/* On a light background */
.live-updates-teaser.light {
  color: #0ea5e9;
  border-bottom: 1px dashed #7dd3fc;
}
.live-updates-teaser.light:hover {
  color: #0284c7;
  border-bottom-color: #0284c7;
}
</style>
