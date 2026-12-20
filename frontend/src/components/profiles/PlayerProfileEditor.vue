<template>
  <div class="p-5 text-fg">
    <div
      class="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4 pr-12"
    >
      <h2 class="text-2xl font-bold">Customize Profile</h2>
      <div class="flex gap-3">
        <AppButton @click="handleCancel">Cancel</AppButton>
        <AppButton
          variant="primary"
          :disabled="!hasChanges || saving"
          @click="handlePublish"
        >
          {{ saving ? 'Saving...' : 'Publish' }}
        </AppButton>
      </div>
    </div>

    <p
      v-if="hasChanges"
      class="mb-5 rounded-lg bg-warning/15 px-4 py-3 text-sm text-warning"
    >
      You have unsaved changes
    </p>
    <AppNotice v-if="error" class="mb-5">{{ error }}</AppNotice>

    <div class="grid items-start gap-6 md:grid-cols-[300px_1fr]">
      <div class="rounded-xl bg-surface-alt p-5 md:sticky md:top-5">
        <h3 class="mb-4 font-semibold">Preview</h3>
        <div class="mx-auto max-w-[260px]">
          <PlayerPhotoOverlay :photo-url="previewPhotoUrl" v-bind="overlay" />
        </div>
        <p class="mt-3 text-center text-xs text-fg-muted">
          This is how your profile photo will appear
        </p>
      </div>

      <div>
        <AppCard class="mb-6">
          <PlayerPhotoUpload
            :photo1-url="localState.photo_1_url"
            :photo2-url="localState.photo_2_url"
            :photo3-url="localState.photo_3_url"
            :profile-photo-slot="localState.profile_photo_slot"
            :overlay="overlay"
            @update="handlePhotoUpdate"
          />
        </AppCard>

        <ProfileSection title="Overlay Style">
          <div
            class="grid grid-cols-2 gap-3 sm:grid-cols-4"
            role="group"
            aria-label="Overlay Style"
          >
            <AppChip
              v-for="style in overlayStyles"
              :key="style.value"
              block
              class="items-center"
              :selected="localState.overlay_style === style.value"
              @click="localState.overlay_style = style.value"
            >
              <span class="text-2xl" aria-hidden="true">{{ style.icon }}</span>
              {{ style.label }}
            </AppChip>
          </div>
        </ProfileSection>

        <ProfileSection title="Colors">
          <p class="mb-4 text-sm text-fg-muted">
            Choose colors using the color picker or enter a hex code
          </p>
          <AppButton
            v-if="hasClubColors"
            class="mb-4 w-full"
            @click="applyClubColors"
          >
            Use Club Colors
          </AppButton>
          <div class="space-y-5">
            <ColorInput
              v-model="localState.primary_color"
              label="Primary Color"
              help-text="Main background color for your profile card"
            />
            <ColorInput
              v-model="localState.accent_color"
              label="Secondary Color"
              help-text="Color for highlights and borders"
            />
            <ColorInput
              v-model="localState.text_color"
              label="Text Color"
              help-text="Color for your shirt number and position"
            />
          </div>
        </ProfileSection>

        <ProfileSection title="Player Information">
          <div class="grid gap-4 sm:grid-cols-[1fr_2fr]">
            <AppField label="Shirt Number" for="playerNumber">
              <AppInput
                id="playerNumber"
                :model-value="localState.player_number || '—'"
                disabled
              />
              <p class="mt-1 text-xs text-fg-muted">Set by team manager</p>
            </AppField>
            <div role="group" aria-label="Positions">
              <p class="mb-1 text-sm font-semibold">Positions</p>
              <PositionPicker v-model="localState.positions" />
              <p class="mt-1 text-xs text-fg-muted">
                First position is your primary
              </p>
            </div>
          </div>
        </ProfileSection>

        <ProfileSection title="Social Media">
          <p class="mb-4 text-sm text-fg-muted">
            Enter your username only (without @ or full URL)
          </p>
          <div class="space-y-4">
            <AppField
              v-for="[key, label] in NETWORKS"
              :key="key"
              :label="label"
              :for="key"
            >
              <AppInput
                :id="key"
                v-model="localState[`${key}_handle`]"
                placeholder="username"
                maxlength="30"
              />
            </AppField>
          </div>
        </ProfileSection>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { ask } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import { parsePositions, profilePhoto } from '@/utils/playerProfile';
import ColorInput from '@/components/shared/ColorInput.vue';
import PositionPicker from '@/components/shared/PositionPicker.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCard from '@/components/ui/AppCard.vue';
import AppChip from '@/components/ui/AppChip.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import PlayerPhotoOverlay, { DEFAULT_KIT } from './PlayerPhotoOverlay.vue';
import PlayerPhotoUpload from './PlayerPhotoUpload.vue';
import ProfileSection from './ProfileSection.vue';

const emit = defineEmits(['close', 'saved']);

const NETWORKS = [
  ['instagram', 'Instagram'],
  ['snapchat', 'Snapchat'],
  ['tiktok', 'TikTok'],
];

const authStore = useAuthStore();
const saving = ref(false);
const error = ref(null);

// Overlay style options
const overlayStyles = [
  { value: 'badge', label: 'Badge', icon: '🏅' },
  { value: 'jersey', label: 'Shirt', icon: '👕' },
  { value: 'caption', label: 'Caption', icon: '📝' },
  { value: 'none', label: 'None', icon: '🚫' },
];

// Get club colors for defaults
const getClubColors = () => {
  const club = authStore.state.profile?.club;
  const team = authStore.state.profile?.team;
  // Try club colors first, then team's club colors
  const primary = club?.primary_color || team?.club?.primary_color;
  const secondary = club?.secondary_color || team?.club?.secondary_color;
  return { primary, secondary };
};

// Initialize local state from profile
const getInitialState = () => {
  const profile = authStore.state.profile || {};
  const clubColors = getClubColors();
  return {
    photo_1_url: profile.photo_1_url || null,
    photo_2_url: profile.photo_2_url || null,
    photo_3_url: profile.photo_3_url || null,
    profile_photo_slot: profile.profile_photo_slot || null,
    overlay_style: profile.overlay_style || 'badge',
    // Default to club colors if profile colors not set
    primary_color:
      profile.primary_color || clubColors.primary || DEFAULT_KIT.primary,
    text_color: profile.text_color || DEFAULT_KIT.text,
    accent_color:
      profile.accent_color || clubColors.secondary || DEFAULT_KIT.accent,
    player_number: profile.player_number || '',
    // positions may be a JSON string from the database
    positions: parsePositions(profile.positions),
    // Social media handles
    instagram_handle: profile.instagram_handle || '',
    snapchat_handle: profile.snapchat_handle || '',
    tiktok_handle: profile.tiktok_handle || '',
  };
};

// Apply club colors to current state
const applyClubColors = () => {
  const clubColors = getClubColors();
  if (clubColors.primary) {
    localState.value.primary_color = clubColors.primary;
  }
  if (clubColors.secondary) {
    localState.value.accent_color = clubColors.secondary;
  }
};

// Check if club colors are available
const hasClubColors = computed(() => {
  const clubColors = getClubColors();
  return !!(clubColors.primary || clubColors.secondary);
});

const localState = ref(getInitialState());
const savedState = ref(JSON.stringify(getInitialState()));

// Track if there are unsaved changes
const hasChanges = computed(() => {
  return JSON.stringify(localState.value) !== savedState.value;
});

// Get preview photo URL (profile photo or first available)
const previewPhotoUrl = computed(() => profilePhoto(localState.value));

// Primary position for display
const primaryPosition = computed(() => {
  const positions = localState.value.positions;
  return positions && positions.length > 0 ? positions[0] : null;
});

// Handle photo upload update
const handlePhotoUpdate = profile => {
  if (profile) {
    localState.value.photo_1_url = profile.photo_1_url;
    localState.value.photo_2_url = profile.photo_2_url;
    localState.value.photo_3_url = profile.photo_3_url;
    localState.value.profile_photo_slot = profile.profile_photo_slot;
    // Update saved state for photo changes (they're already saved)
    savedState.value = JSON.stringify(localState.value);
  }
};

// Handle cancel
const handleCancel = async () => {
  if (hasChanges.value) {
    const yes = await ask({
      title: 'Leave without saving?',
      message: 'Your changes will be lost.',
      confirmText: 'Leave',
      cancelText: 'Keep editing',
      danger: true,
    });
    if (!yes) return;
  }
  emit('close');
};

// Handle publish
const handlePublish = async () => {
  try {
    saving.value = true;
    error.value = null;

    // Build customization update (player_number is set by team manager)
    const customization = {
      overlay_style: localState.value.overlay_style,
      primary_color: localState.value.primary_color,
      text_color: localState.value.text_color,
      accent_color: localState.value.accent_color,
      positions: localState.value.positions,
      // '' clears a handle; the API reads null as "not sent".
      instagram_handle: localState.value.instagram_handle.trim(),
      snapchat_handle: localState.value.snapchat_handle.trim(),
      tiktok_handle: localState.value.tiktok_handle.trim(),
    };

    await authStore.apiRequest(
      `${getApiBaseUrl()}/api/auth/profile/customization`,
      {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(customization),
      }
    );

    // Refresh profile
    await authStore.fetchProfile();

    // Update saved state
    savedState.value = JSON.stringify(localState.value);

    emit('saved');
  } catch (err) {
    console.error('Save error:', err);
    error.value = err.message || 'Failed to save profile. Please try again.';
  } finally {
    saving.value = false;
  }
};

// Warn on navigation if unsaved changes
const handleBeforeUnload = e => {
  if (hasChanges.value) {
    e.preventDefault();
    e.returnValue = '';
  }
};

onMounted(() => {
  window.addEventListener('beforeunload', handleBeforeUnload);
});

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', handleBeforeUnload);
});

// Watch for profile changes from auth store
watch(
  () => authStore.state.profile,
  () => {
    // Only update if we haven't made changes
    if (!hasChanges.value) {
      localState.value = getInitialState();
      savedState.value = JSON.stringify(localState.value);
    }
  },
  { deep: true }
);

// What PlayerPhotoOverlay draws on a photo.
const overlay = computed(() => ({
  number: localState.value.player_number,
  position: primaryPosition.value,
  overlayStyle: localState.value.overlay_style,
  primaryColor: localState.value.primary_color,
  textColor: localState.value.text_color,
  accentColor: localState.value.accent_color,
}));

// The dialog's own close button asks about unsaved changes too.
defineExpose({ cancel: handleCancel });
</script>
