<template>
  <form
    v-if="form"
    class="mt-3 space-y-4"
    data-testid="channel-form"
    @submit.prevent="submit"
  >
    <div class="grid gap-4 sm:grid-cols-2">
      <AppField label="Platform" :for="`${id}-platform`">
        <AppSelect
          :id="`${id}-platform`"
          v-model="form.platform"
          class="w-full"
          :disabled="editing || busy"
          data-testid="form-platform"
        >
          <option v-for="p in platforms" :key="p.id" :value="p.id">
            {{ p.icon }} {{ p.label }}
          </option>
        </AppSelect>
      </AppField>

      <fieldset v-if="scopeType !== 'global'">
        <legend :class="LEGEND">Who it's for</legend>
        <div class="flex gap-5">
          <AppCheck
            v-for="a in AUDIENCES"
            :key="a.id"
            v-model="form.audience"
            type="radio"
            :name="`${id}-audience`"
            :value="a.id"
            :disabled="editing || busy"
            :data-testid="`form-audience-${a.id}`"
          >
            {{ a.label }}
          </AppCheck>
        </div>
      </fieldset>
    </div>

    <AppField
      label="Name"
      optional
      hint="Only managers see this. It tells your channels apart."
      :for="`${id}-label`"
    >
      <AppInput
        :id="`${id}-label`"
        v-model="form.label"
        maxlength="80"
        :disabled="busy"
        placeholder="e.g. #ifa-announcements or #ifa-hg-u15"
        data-testid="form-label"
      />
    </AppField>

    <AppField :label="destinationLabel" :for="`${id}-destination`">
      <AppInput
        :id="`${id}-destination`"
        v-model="form.destination"
        :disabled="busy"
        :placeholder="
          editing
            ? 'Leave blank to keep the current one'
            : platform?.placeholder
        "
        autocomplete="off"
        data-testid="form-destination"
      />
      <p
        v-if="destinationError"
        :class="ERROR"
        data-testid="form-destination-error"
      >
        {{ destinationError }}
      </p>
    </AppField>

    <AppField
      label="Invite link"
      optional
      :hint="
        inviteError
          ? null
          : 'Shown only to people you approve, or who qualify to join. Anyone who has the link can pass it on, so treat the channel as open to them.'
      "
      :for="`${id}-invite`"
    >
      <AppInput
        :id="`${id}-invite`"
        v-model="form.invite_url"
        :disabled="busy"
        placeholder="The link people use to join"
        autocomplete="off"
        data-testid="form-invite"
      />
      <p v-if="inviteError" :class="ERROR" data-testid="form-invite-error">
        {{ inviteError }}
      </p>
    </AppField>

    <AppCheck
      v-if="threadsOffered"
      v-model="form.post_as_threads"
      :disabled="busy"
      data-testid="form-threads"
    >
      <span class="font-semibold">One post per match</span>
      <span class="block text-xs text-fg-muted">
        For a Discord forum channel: each match gets its own post and its
        updates go into it. Point the webhook at the forum channel itself.
      </span>
    </AppCheck>

    <fieldset>
      <legend :class="LEGEND">What to post</legend>
      <div class="flex flex-wrap gap-x-5">
        <AppCheck
          v-for="m in EVENT_MODES"
          :key="m.id"
          v-model="form.eventsMode"
          type="radio"
          :name="`${id}-events`"
          :value="m.id"
          :disabled="busy"
          :data-testid="`form-events-${m.id}`"
        >
          {{ m.label }}
        </AppCheck>
      </div>
      <div v-if="form.eventsMode === 'some'" class="flex flex-wrap gap-x-5">
        <AppCheck
          v-for="e in offeredEvents"
          :key="e.id"
          v-model="form.events"
          :value="e.id"
          :disabled="busy"
          :data-testid="`form-event-${e.id}`"
        >
          {{ e.label }}
        </AppCheck>
      </div>
      <p
        v-if="form.eventsMode === 'some' && !form.events.length"
        class="mt-1 text-xs text-warning"
        data-testid="form-events-none"
      >
        Nothing is selected, so nothing will be posted.
      </p>
    </fieldset>

    <details
      v-if="platform?.setup_steps?.length"
      class="space-y-2 text-[13px] text-fg-muted"
      :open="!editing"
      data-testid="form-setup"
    >
      <summary class="cursor-pointer font-semibold text-fg">
        How to set up {{ platform.label }}
      </summary>
      <ol :class="STEPS">
        <li v-for="(step, i) in platform.setup_steps" :key="i">{{ step }}</li>
      </ol>
      <template
        v-if="
          form.audience === 'players' && platform.player_setup_steps?.length
        "
      >
        <p class="font-semibold text-fg">For a player channel</p>
        <ol :class="STEPS" data-testid="form-player-setup">
          <li v-for="(step, i) in platform.player_setup_steps" :key="i">
            {{ step }}
          </li>
        </ol>
      </template>
      <p v-if="platform.age_note" data-testid="form-age-note">
        {{ platform.age_note }}
      </p>
      <p>
        You own and moderate this channel. Missing Table only posts match
        updates to it.
      </p>
      <AppButton
        variant="quiet"
        class="-ml-2 text-left"
        data-testid="form-open-guide"
        @click="
          emit('open-guide', {
            platform: form.platform,
            audience: form.audience,
          })
        "
      >
        Full guide: permissions, invite links and private channels
      </AppButton>
    </details>

    <div class="flex gap-2">
      <AppButton
        type="submit"
        variant="primary"
        :disabled="!valid || busy"
        data-testid="form-save"
      >
        {{ busy ? 'Saving…' : editing ? 'Save' : 'Add channel' }}
      </AppButton>
      <AppButton
        :disabled="busy"
        data-testid="form-cancel"
        @click="emit('cancel')"
      >
        Cancel
      </AppButton>
    </div>
  </form>
</template>

<script setup>
import { computed, useId, watch } from 'vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppCheck from '@/components/ui/AppCheck.vue';
import AppField from '@/components/ui/AppField.vue';
import AppInput from '@/components/ui/AppInput.vue';
import AppSelect from '@/components/ui/AppSelect.vue';

/**
 * Add or edit one notification channel (SB-1605). The parent owns the form
 * object; validation patterns and setup steps come from the platform registry.
 * Platform and audience are fixed once a channel exists.
 */
const LEGEND = 'mb-1 text-sm font-semibold text-fg';
const ERROR = 'mt-1 text-xs text-danger';
const STEPS = 'ml-5 list-decimal space-y-1';
const AUDIENCES = [
  { id: 'fans', label: 'Fans' },
  { id: 'players', label: 'Players' },
];
const EVENT_MODES = [
  { id: 'all', label: 'Every match event' },
  { id: 'some', label: 'Only these' },
];

const id = useId();
const form = defineModel({ type: Object, default: null });
const props = defineProps({
  platforms: { type: Array, required: true },
  eventTypes: { type: Array, required: true },
  scopeType: { type: String, required: true },
  editing: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
});
const emit = defineEmits(['submit', 'cancel', 'open-guide']);

const platform = computed(() =>
  props.platforms.find(p => p.id === form.value?.platform)
);

// Match threads (SB-1606): platforms that have them, except a club players
// room, which stays flat.
const threadsOffered = computed(
  () =>
    Boolean(platform.value?.capabilities?.includes('threads')) &&
    !(props.scopeType === 'club' && form.value?.audience === 'players')
);

watch(threadsOffered, offered => {
  if (!offered && form.value) form.value.post_as_threads = false;
});

// Player-only events (SB-1610, e.g. lineup posted) only make sense on a
// squad's player channel; anywhere else they would never be sent.
const playerChannel = computed(
  () => props.scopeType === 'team' && form.value?.audience === 'players'
);

const offeredEvents = computed(() =>
  props.eventTypes.filter(e => !e.player_only || playerChannel.value)
);

watch(playerChannel, isPlayerChannel => {
  if (isPlayerChannel || !form.value?.events) return;
  const playerOnly = new Set(
    props.eventTypes.filter(e => e.player_only).map(e => e.id)
  );
  form.value.events = form.value.events.filter(id => !playerOnly.has(id));
});

const destinationLabel = computed(
  () => platform.value?.destination_label || 'Destination'
);

const matches = (pattern, value) => {
  try {
    return new RegExp(pattern).test(value);
  } catch {
    return true; // the server checks again
  }
};

const destinationError = computed(() => {
  const value = form.value?.destination.trim();
  if (!value || !platform.value) return null;
  return matches(platform.value.destination_pattern, value)
    ? null
    : platform.value.destination_error;
});

const inviteError = computed(() => {
  const value = form.value?.invite_url.trim();
  if (!value || !platform.value?.invite_pattern) return null;
  return matches(platform.value.invite_pattern, value)
    ? null
    : platform.value.invite_error;
});

const valid = computed(() => {
  if (!form.value || !platform.value) return false;
  const hasDestination = Boolean(form.value.destination.trim());
  if (!props.editing && !hasDestination) return false;
  return !destinationError.value && !inviteError.value;
});

const submit = () => {
  if (valid.value) emit('submit');
};
</script>
