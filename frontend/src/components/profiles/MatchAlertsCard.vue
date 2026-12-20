<template>
  <!-- The squads a fan gets alerts for, from their own club (picker) or any
       club (Follow buttons). The team a manager assigned is shown apart and
       never changed here; chat channels are a separate card. Following nothing
       is normal, so it prompts. -->
  <ProfileSection
    v-if="teamOptions"
    title="Match alerts"
    data-testid="my-team-card"
  >
    <div class="space-y-3 text-sm">
      <p class="text-fg-muted">
        Get notified about kickoffs, goals and final scores for the squads you
        pick.
      </p>
      <p
        v-if="deviceStep !== 'done' && deviceStep !== 'follow'"
        class="rounded-lg border border-line bg-surface-alt px-3 py-2"
        data-testid="alerts-device-off"
      >
        <template v-if="deviceStep === 'unsupported'">
          This browser can't show alerts.
        </template>
        <template v-else>
          Alerts aren't on for this device yet.
          <AppButton variant="quiet" @click="openSetupGuide('profile')">
            Turn on
          </AppButton>
        </template>
      </p>
      <p v-if="currentOption" data-testid="assigned-team">
        Your team: <strong>{{ optionLabel(currentOption) }}</strong>
        <span class="block text-xs text-fg-muted">
          set by your team manager
        </span>
      </p>

      <h4 :class="GROUP">Your club</h4>
      <p v-if="teamOptions.status === 'no_club'" data-testid="my-team-no-club">
        Your account isn't linked to a club yet
      </p>
      <template v-else>
        <ul
          v-if="clubAlerts.length"
          class="mb-3 flex flex-wrap gap-2"
          data-testid="followed-squads"
        >
          <li v-for="chip in clubAlerts" :key="chip.key">
            <ClearChip
              :aria-label="`Stop alerts for ${chip.label}`"
              :data-testid="`remove-${chip.key}`"
              @click="stopAlerts(chip)"
            >
              <span>{{ chip.label }}</span>
            </ClearChip>
          </li>
        </ul>
        <p v-else class="text-fg-muted" data-testid="my-team-prompt">
          Choose the squads in your club you want match alerts for.
        </p>
        <AppButton
          variant="primary"
          data-testid="choose-squads"
          @click="openSquadPicker"
        >
          {{ clubAlerts.length ? 'Change squads' : 'Choose squads' }}
        </AppButton>
      </template>

      <h4 :class="GROUP">Other teams</h4>
      <ul
        v-if="otherAlerts.length"
        class="mb-3 flex flex-wrap gap-2"
        data-testid="other-alerts"
      >
        <li v-for="chip in otherAlerts" :key="chip.key">
          <ClearChip
            :aria-label="`Stop alerts for ${chip.label}`"
            :data-testid="`remove-${chip.key}`"
            @click="stopAlerts(chip)"
          >
            <span>{{ chip.label }}</span>
          </ClearChip>
        </li>
      </ul>
      <p class="text-fg-muted" data-testid="other-alerts-hint">
        Follow any team from its page on the Fixtures tab.
      </p>
      <AppNotice
        v-if="squadSaveError && !showSquadPicker"
        data-testid="team-card-error"
      >
        {{ squadSaveError }}
      </AppNotice>
    </div>
  </ProfileSection>

  <!-- Any squads in the fan's own club (SB-1608) -->
  <AppDialog
    v-if="showSquadPicker"
    title="Choose your squads"
    data-testid="squad-picker"
    @close="closeSquadPicker"
  >
    <p class="text-sm text-fg-muted">
      Get match alerts for any squads in your club. This doesn't change your
      team or which chat channels you can join.
    </p>
    <fieldset
      v-for="group in squadGroups"
      :key="group.league"
      class="rounded-lg border border-line px-3 pb-2"
    >
      <legend class="px-1 text-sm font-semibold">{{ group.league }}</legend>
      <label
        v-for="o in group.options"
        :key="squadKey(o.team_id, o.age_group.id)"
        class="flex min-h-[36px] cursor-pointer items-center gap-2 text-sm"
      >
        <input
          type="checkbox"
          :checked="selectedSquads.has(squadKey(o.team_id, o.age_group.id))"
          :data-testid="`squad-${o.team_id}-${o.age_group.id}`"
          @change="toggleSquad(o)"
        />
        <span>{{ squadOptionLabel(o) }}</span>
      </label>
    </fieldset>
    <AppNotice v-if="squadSaveError" data-testid="squad-save-error">
      {{ squadSaveError }}
    </AppNotice>
    <template #footer>
      <AppButton @click="closeSquadPicker">Cancel</AppButton>
      <AppButton
        variant="primary"
        data-testid="save-squads"
        :disabled="squadSaving"
        @click="saveSquads"
      >
        {{ squadSaving ? 'Saving...' : 'Save' }}
      </AppButton>
    </template>
  </AppDialog>
</template>

<script setup>
import { onMounted } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppDialog from '@/components/ui/AppDialog.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import ClearChip from '@/components/ui/ClearChip.vue';
import { useMatchAlerts } from '@/composables/useMatchAlerts';
import {
  openSetupGuide,
  useNotificationSetup,
} from '@/composables/useNotificationSetup';
import ProfileSection from './ProfileSection.vue';

const GROUP =
  'pt-2 text-xs font-semibold uppercase tracking-wide text-fg-muted';

const { currentStep: deviceStep } = useNotificationSetup();
const {
  teamOptions,
  showSquadPicker,
  squadSaving,
  squadSaveError,
  selectedSquads,
  currentOption,
  clubAlerts,
  otherAlerts,
  stopAlerts,
  squadGroups,
  squadKey,
  optionLabel,
  squadOptionLabel,
  fetchTeamOptions,
  openSquadPicker,
  closeSquadPicker,
  toggleSquad,
  saveSquads,
} = useMatchAlerts();

onMounted(fetchTeamOptions);
</script>
