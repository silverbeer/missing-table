<template>
  <AppField label="Team Name" for="team-name">
    <AppInput
      id="team-name"
      v-model="form.name"
      required
      data-testid="team-name-input"
      placeholder="e.g., New York City FC, Boston United..."
    />
  </AppField>
  <AppField label="City" for="team-city" optional>
    <AppInput
      id="team-city"
      v-model="form.city"
      data-testid="team-city-input"
      placeholder="e.g., New York, Boston..."
    />
  </AppField>
  <AppField
    label="Parent Club"
    for="team-club"
    :hint="
      ownClubId
        ? 'Teams you create will be assigned to your club'
        : 'Link this team to a parent club organization'
    "
  >
    <ClubCombobox
      v-model="form.clubId"
      input-id="team-club"
      :clubs="clubs"
      label="Parent club"
      :clear-label="ownClubId ? '' : 'Independent Team (No Parent Club)'"
      :disabled="!!ownClubId"
      data-testid="team-club-select"
    />
  </AppField>
</template>

<script setup>
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import ClubCombobox from '@/components/ui/ClubCombobox.vue';

/** The fields a new team and an existing one share. `v-model` is the form. */
defineProps({
  clubs: { type: Array, required: true },
  ownClubId: { type: Number, default: null },
});
const form = defineModel({ type: Object, required: true });
</script>
