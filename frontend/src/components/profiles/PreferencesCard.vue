<template>
  <AppCard data-testid="preferences-card">
    <header class="mb-4">
      <h3 class="text-lg font-bold">Preferences</h3>
      <p class="text-sm text-fg-muted">
        Saved to your account, so they follow you to every device.
      </p>
    </header>

    <div>
      <label for="default-age-group" class="block font-semibold">
        Default age group
      </label>
      <p class="mb-3 mt-1 text-sm text-fg-muted">
        Table and Matches open on this age group. Picking a different one on
        those pages still sticks there.
      </p>
      <div class="max-w-[320px]">
        <AppSelect
          id="default-age-group"
          v-model="selected"
          class="w-full"
          data-testid="default-age-group-select"
          :disabled="saving || loadFailed"
          @change="save"
        >
          <option value="">{{ automaticLabel }}</option>
          <option v-for="ag in ageGroups" :key="ag.id" :value="String(ag.id)">
            {{ ag.name }}
          </option>
        </AppSelect>
      </div>
      <p
        v-if="status"
        :class="[
          'mt-2 text-sm',
          statusIsError ? 'text-danger' : 'text-fg-muted',
        ]"
        role="status"
        data-testid="preference-status"
      >
        {{ status }}
      </p>
    </div>
  </AppCard>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import AppCard from '@/components/ui/AppCard.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import { useFilterMemory } from '@/composables/useFilterMemory';
import { byName } from '@/utils/referenceLists';

const authStore = useAuthStore();

const ageGroups = ref([]);
const loadFailed = ref(false);
const saving = ref(false);
const status = ref('');
const statusIsError = ref(false);

// '' = no preference. Kept as a string so the empty option compares cleanly.
const toSelected = id => (id === null || id === undefined ? '' : String(id));
const selected = ref(toSelected(authStore.preferredAgeGroupId?.value));

watch(
  () => authStore.preferredAgeGroupId?.value,
  id => {
    if (!saving.value) selected.value = toSelected(id);
  }
);

// Say what "automatic" resolves to, so the empty option is not a mystery.
const automaticLabel = computed(() => {
  const teamAgeGroup = authStore.userAgeGroupId?.value;
  const name = ageGroups.value.find(ag => ag.id === teamAgeGroup)?.name;
  return name ? `Automatic (my team: ${name})` : 'Automatic (U14)';
});

// Same per-viewer key the Table and Matches tabs use.
const userKey = () =>
  authStore.state?.profile?.id ?? authStore.state?.user?.id ?? null;

const save = async () => {
  saving.value = true;
  status.value = '';
  const id = selected.value === '' ? null : Number(selected.value);
  const result = await authStore.updatePreferences({
    default_age_group_id: id,
  });
  saving.value = false;

  if (result.success) {
    // Last pick wins, so a remembered pick would hide the new preference on
    // this device. Drop it here so the change shows on the next visit.
    useFilterMemory('table', userKey).clear();
    useFilterMemory('matches', userKey).clear();
    useFilterMemory('tournament', userKey).clear();
    statusIsError.value = false;
    status.value = 'Saved';
  } else {
    selected.value = toSelected(authStore.preferredAgeGroupId?.value);
    statusIsError.value = true;
    status.value = result.error || 'Could not save. Please try again.';
  }
};

onMounted(async () => {
  try {
    const data = await authStore.apiRequest(
      `${getApiBaseUrl()}/api/age-groups`
    );
    ageGroups.value = byName(data);
  } catch (err) {
    console.error('Error fetching age groups:', err);
    loadFailed.value = true;
    statusIsError.value = true;
    status.value = 'Age groups could not be loaded.';
  }
});
</script>
