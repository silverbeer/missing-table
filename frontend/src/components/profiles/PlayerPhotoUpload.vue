<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between">
      <h3 class="text-lg font-bold">Profile Photos</h3>
      <AppButton variant="quiet" @click="showHelp = !showHelp">Help</AppButton>
    </div>

    <div
      v-if="showHelp"
      class="space-y-3 rounded-lg border border-line bg-surface-alt p-4 text-sm"
    >
      <h4 class="font-semibold">Photo Requirements</h4>
      <ul class="list-disc pl-5">
        <li><strong>Max size:</strong> 500KB per photo</li>
        <li><strong>Formats:</strong> JPG, PNG, or WebP</li>
        <li><strong>Tip:</strong> Square photos look best!</li>
      </ul>

      <h4 class="font-semibold">iPhone: How to Resize Photos</h4>
      <ol class="list-decimal pl-5">
        <li>Open the <strong>Photos</strong> app</li>
        <li>Select your photo and tap <strong>Edit</strong></li>
        <li>Tap the <strong>crop</strong> icon (square with arrows)</li>
        <li>Choose <strong>Square</strong> aspect ratio</li>
        <li>Tap <strong>Done</strong></li>
        <li>
          To reduce file size: Use the <strong>Shortcuts</strong> app with
          "Resize Image"
        </li>
      </ol>
      <AppButton variant="primary" @click="showHelp = false">Got it!</AppButton>
    </div>

    <div class="grid grid-cols-2 gap-3 sm:grid-cols-3">
      <div
        v-for="slot in [1, 2, 3]"
        :key="slot"
        :class="[
          'relative aspect-square overflow-hidden rounded-xl border-2 bg-surface-alt',
          profilePhotoSlot === slot ? 'border-accent-400' : 'border-line',
          !photos[slot] && 'border-dashed hover:border-fg-muted',
        ]"
        :data-testid="`photo-slot-${slot}`"
      >
        <span
          v-if="profilePhotoSlot === slot"
          class="absolute left-0 top-0 z-10 rounded-br-lg bg-accent-400 px-2 py-1 text-brand-900"
          role="img"
          aria-label="Profile photo"
        >
          <svg viewBox="0 0 20 20" fill="currentColor" class="h-3.5 w-3.5">
            <path :d="STAR" />
          </svg>
        </span>

        <PlayerPhotoOverlay
          v-if="photos[slot]"
          :photo-url="photos[slot]"
          v-bind="overlay"
        />
        <button
          v-else
          type="button"
          class="flex h-full w-full flex-col items-center justify-center gap-2 text-sm font-medium text-fg-muted"
          @click="triggerUpload(slot)"
        >
          <span class="text-3xl leading-none" aria-hidden="true">+</span>
          Photo {{ slot }}
        </button>

        <div
          v-if="uploadingSlot === slot"
          class="absolute inset-0 flex items-center justify-center bg-black/60 text-sm text-white"
          role="status"
        >
          Uploading...
        </div>
        <div
          v-else-if="photos[slot]"
          class="absolute bottom-2 right-2 flex gap-1"
        >
          <button
            v-if="profilePhotoSlot !== slot"
            type="button"
            :class="[PHOTO_BUTTON, 'text-warning']"
            aria-label="Set as profile photo"
            title="Set as profile photo"
            @click="setAsProfile(slot)"
          >
            <svg viewBox="0 0 20 20" fill="currentColor" class="h-4 w-4">
              <path :d="STAR" />
            </svg>
          </button>
          <button
            type="button"
            :class="[PHOTO_BUTTON, 'text-danger']"
            aria-label="Delete photo"
            title="Delete photo"
            @click="deletePhoto(slot)"
          >
            <svg viewBox="0 0 20 20" fill="currentColor" class="h-4 w-4">
              <path
                fill-rule="evenodd"
                clip-rule="evenodd"
                d="M9 2a1 1 0 00-.894.553L7.382 4H4a1 1 0 000 2v10a2 2 0 002 2h8a2 2 0 002-2V6a1 1 0 100-2h-3.382l-.724-1.447A1 1 0 0011 2H9zM7 8a1 1 0 012 0v6a1 1 0 11-2 0V8zm5-1a1 1 0 00-1 1v6a1 1 0 102 0V8a1 1 0 00-1-1z"
              />
            </svg>
          </button>
        </div>

        <input
          :ref="el => (fileInputs[slot] = el)"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          class="hidden"
          @change="handleFileSelect($event, slot)"
        />
      </div>
    </div>

    <AppNotice v-if="error">{{ error }}</AppNotice>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { ask } from '@/composables/useMessages';
import { getApiBaseUrl } from '@/config/api';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import PlayerPhotoOverlay from './PlayerPhotoOverlay.vue';

/** A player's three photos. Each change is saved at once. */
const props = defineProps({
  photo1Url: { type: String, default: null },
  photo2Url: { type: String, default: null },
  photo3Url: { type: String, default: null },
  profilePhotoSlot: { type: Number, default: null },
  overlay: { type: Object, default: () => ({}) }, // PlayerPhotoOverlay's props
});
const emit = defineEmits(['update']);

const STAR =
  'M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z';
const PHOTO_BUTTON =
  'flex h-9 w-9 items-center justify-center rounded-md bg-card/90 hover:bg-card';

const authStore = useAuthStore();
const fileInputs = ref({});
const uploadingSlot = ref(null);
const error = ref(null);
const showHelp = ref(false);

// Reactive photos object
const photos = ref({
  1: props.photo1Url,
  2: props.photo2Url,
  3: props.photo3Url,
});

// Watch for prop changes
watch(
  () => [props.photo1Url, props.photo2Url, props.photo3Url],
  ([p1, p2, p3]) => {
    photos.value = { 1: p1, 2: p2, 3: p3 };
  }
);

const triggerUpload = slot => {
  if (fileInputs.value[slot]) {
    fileInputs.value[slot].click();
  }
};

const handleFileSelect = async (event, slot) => {
  const file = event.target.files[0];
  if (!file) return;

  // Reset file input
  event.target.value = '';

  // Validate file type
  const validTypes = ['image/jpeg', 'image/png', 'image/webp'];
  if (!validTypes.includes(file.type)) {
    error.value = 'Invalid file type. Please use JPG, PNG, or WebP.';
    return;
  }

  // Validate file size (500KB)
  const maxSize = 500 * 1024;
  if (file.size > maxSize) {
    error.value = `File too large (${(file.size / 1024).toFixed(0)}KB). Maximum is 500KB.`;
    return;
  }

  // Upload
  try {
    uploadingSlot.value = slot;
    error.value = null;

    const formData = new FormData();
    formData.append('file', file);

    const response = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/auth/profile/photo/${slot}`,
      {
        method: 'POST',
        body: formData,
      }
    );

    // Update local state
    photos.value[slot] = response.photo_url;

    // Emit update event with full profile
    emit('update', response.profile);
  } catch (err) {
    console.error('Upload error:', err);
    error.value = err.message || 'Failed to upload photo. Please try again.';
  } finally {
    uploadingSlot.value = null;
  }
};

const deletePhoto = async slot => {
  const yes = await ask({
    title: 'Delete this photo?',
    confirmText: 'Delete',
    danger: true,
  });
  if (!yes) return;

  try {
    uploadingSlot.value = slot;
    error.value = null;

    const response = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/auth/profile/photo/${slot}`,
      {
        method: 'DELETE',
      }
    );

    // Update local state
    photos.value[slot] = null;

    // Emit update event
    emit('update', response.profile);
  } catch (err) {
    console.error('Delete error:', err);
    error.value = err.message || 'Failed to delete photo. Please try again.';
  } finally {
    uploadingSlot.value = null;
  }
};

const setAsProfile = async slot => {
  try {
    error.value = null;

    const response = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/auth/profile/photo/profile-slot`,
      {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ slot }),
      }
    );

    // Emit update event
    emit('update', response.profile);
  } catch (err) {
    console.error('Set profile error:', err);
    error.value =
      err.message || 'Failed to set profile photo. Please try again.';
  }
};
</script>
