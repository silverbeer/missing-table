<template>
  <AdminPage
    title="Clubs Management"
    testid="admin-clubs"
    :loading="loading"
    :error="error"
    :empty="!records.length"
    empty-title="No clubs"
    empty-text="Get started by creating a new club."
    @retry="load"
  >
    <template #actions>
      <AppButton variant="primary" @click="open()">Add Club</AppButton>
    </template>
    <template #top>
      <AppInput
        v-model="search"
        type="search"
        class="mb-4"
        placeholder="Search clubs by name…"
        aria-label="Search clubs by name"
        data-testid="club-search"
      />
    </template>

    <EmptyState v-if="!found.length" data-testid="club-search-empty"
      >No clubs match "{{ search }}".</EmptyState
    >
    <div v-else class="grid items-start gap-4 md:grid-cols-2 lg:grid-cols-3">
      <ClubCard
        v-for="club in found"
        :key="club.id"
        :club="club"
        @edit="open(club)"
        @delete="remove(club)"
      />
    </div>
  </AdminPage>

  <AdminRecordDialog
    v-if="form"
    :title="dialogTitle"
    :saving="saving"
    :error="formError"
    :save-label="editing ? 'Save Changes' : 'Create Club'"
    @save="save"
    @close="close"
  >
    <AppField label="Club Name" for="club-name">
      <AppInput
        id="club-name"
        v-model="form.name"
        required
        placeholder="e.g., IFA"
      />
    </AppField>
    <AppField label="City" for="club-city">
      <AppInput
        id="club-city"
        v-model="form.city"
        required
        placeholder="e.g., Weymouth, MA"
      />
    </AppField>
    <AppField label="Website" for="club-website" optional>
      <AppInput
        id="club-website"
        v-model="form.website"
        type="url"
        placeholder="e.g., https://ifasoccer.com"
      />
    </AppField>
    <AppField label="Description" for="club-description" optional>
      <AppInput
        id="club-description"
        v-model="form.description"
        multiline
        rows="3"
        placeholder="Brief description of the club"
      />
    </AppField>
    <AppCheck v-model="form.pro_academy">Professional Academy</AppCheck>

    <template v-if="editing">
      <LogoPicker
        v-model="logo"
        label="Club Logo"
        :url="form.logo_url"
        :disabled="saving"
      />
      <div class="grid grid-cols-2 gap-4">
        <ClubColour v-model="form.primary_color" label="Primary Color" />
        <ClubColour v-model="form.secondary_color" label="Secondary Color" />
      </div>
      <div
        role="img"
        aria-label="Color Preview"
        class="h-10 rounded-lg border border-line"
        :style="{
          background: `linear-gradient(to right, ${form.primary_color}, ${form.secondary_color})`,
        }"
      ></div>
    </template>
    <AppNotice v-else tone="info">
      After creating a club, you can link teams to it in the Teams Management
      section.
    </AppNotice>

    <template v-if="editing" #after>
      <InstagramTagsEditor kind="clubs" :entity-id="editing.id" />
    </template>
  </AdminRecordDialog>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import EmptyState from '@/components/ui/EmptyState.vue';
import { useAdminRecords } from '@/composables/useAdminRecords';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import AdminPage from './AdminPage.vue';
import AdminRecordDialog from './AdminRecordDialog.vue';
import InstagramTagsEditor from './InstagramTagsEditor.vue';
import LogoPicker from './LogoPicker.vue';
import ClubCard from './clubs/ClubCard.vue';
import ClubColour from './clubs/ClubColour.vue';

// What the database seeds for a club nobody has branded.
const NO_COLOUR = { primary: '#6B7280', secondary: '#374151' };

const authStore = useAuthStore();
const logo = ref(null);

const uploadLogo = async (form, clubId) => {
  if (!logo.value) return;
  const body = new FormData();
  body.append('file', logo.value);
  const { logo_url } = await authStore.apiRequest(
    `${getApiBaseUrl()}/api/clubs/${clubId}/logo`,
    { method: 'POST', body }
  );
  form.logo_url = logo_url;
  logo.value = null;
};

const {
  records,
  loading,
  error,
  load,
  form,
  editing,
  saving,
  formError,
  dialogTitle,
  open,
  close,
  save,
  remove,
} = useAdminRecords('clubs', {
  noun: 'club',
  query: '?include_teams=false',
  blank: {
    name: '',
    city: '',
    website: '',
    description: '',
    pro_academy: false,
  },
  toForm: club => ({
    name: club.name || '',
    city: club.city || '',
    website: club.website || '',
    description: club.description || '',
    logo_url: club.logo_url || '',
    primary_color: club.primary_color || NO_COLOUR.primary,
    secondary_color: club.secondary_color || NO_COLOUR.secondary,
    pro_academy: club.pro_academy || false,
  }),
  beforeSave: uploadLogo,
  deleteNote:
    'This will only delete the club. Teams will become independent teams.',
});
watch(editing, () => (logo.value = null));

const search = ref('');
const found = computed(() => {
  const q = search.value.trim().toLowerCase();
  return records.value
    .filter(club => (club.name || '').toLowerCase().includes(q))
    .sort((a, b) => (a.name || '').localeCompare(b.name || ''));
});

onMounted(load);
</script>
