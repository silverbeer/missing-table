<template>
  <div class="grid gap-4 sm:grid-cols-2">
    <AppField label="Team" for="player-team">
      <TeamCombobox
        v-model="form.team_id"
        input-id="player-team"
        :teams="teams"
        label="Team"
        required
      />
    </AppField>
    <AppField label="Season" for="player-season">
      <AppSelect
        id="player-season"
        v-model="form.season_id"
        class="w-full"
        required
      >
        <option :value="null" disabled>Select season</option>
        <option v-for="season in seasons" :key="season.id" :value="season.id">
          {{ season.name }}
        </option>
      </AppSelect>
    </AppField>
    <AppField label="Age Group" for="player-age" :hint="ageHint">
      <AppSelect id="player-age" v-model="form.age_group_id" class="w-full">
        <option :value="null">{{ noAge }}</option>
        <option v-for="a in ageGroups" :key="a.id" :value="a.id">
          {{ a.name }}
        </option>
      </AppSelect>
    </AppField>
    <AppField
      label="Shirt Number"
      for="player-shirt"
      :optional="!shirtRequired"
    >
      <AppInput
        id="player-shirt"
        v-model="form.jersey_number"
        type="number"
        min="1"
        max="99"
        :required="shirtRequired"
      />
    </AppField>
  </div>
</template>

<script setup>
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import TeamCombobox from '@/components/ui/TeamCombobox.vue';

/** Which team, when, at what age and with what number. `v-model` is the form. */
defineProps({
  teams: { type: Array, required: true },
  seasons: { type: Array, required: true },
  ageGroups: { type: Array, required: true },
  // What no age group means here.
  noAge: { type: String, required: true },
  ageHint: { type: String, default: null },
  shirtRequired: { type: Boolean, default: false },
});
const form = defineModel({ type: Object, required: true });
</script>
