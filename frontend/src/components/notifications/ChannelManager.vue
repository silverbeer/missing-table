<template>
  <section data-testid="channel-manager">
    <header class="mb-3 space-y-1 text-sm text-fg-muted">
      <h3 v-if="heading" class="text-lg font-semibold text-fg">
        {{ heading }}
      </h3>
      <p>
        Missing Table posts live match updates to these chat channels. A webhook
        URL or chat ID works like a password, so once saved only its last four
        characters are shown.
      </p>
      <p data-testid="manager-owns-note">
        These channels are community-run: you own and moderate them, and Missing
        Table does not. Invite links can be passed on, so treat a channel as
        open to anyone who has its link.
      </p>
      <AppButton
        v-if="scopeType !== 'global'"
        variant="quiet"
        class="-ml-2"
        data-testid="open-guide"
        @click="openGuide()"
      >
        Setup guide: Slack, Telegram and Discord
      </AppButton>
    </header>

    <ChannelSetupGuide
      v-if="guide"
      :initial-tab="guide.tab"
      :initial-platform="guide.platform"
      @close="guide = null"
    />
    <ConfirmModal
      :show="Boolean(removing)"
      variant="danger"
      title="Remove this channel?"
      :message="
        removing &&
        `Missing Table stops posting to &quot;${channelName(removing)}&quot;, and people who joined through it lose the link.`
      "
      confirm-text="Remove"
      loading-text="Removing…"
      :loading="busyId !== null"
      @confirm="remove"
      @cancel="removing = null"
    />

    <AppNotice
      v-if="flash"
      :tone="flash.kind === 'error' ? 'danger' : 'success'"
      class="mb-3"
      :data-testid="`flash-${flash.kind}`"
    >
      {{ flash.text }}
    </AppNotice>

    <p v-if="loading" class="text-sm text-fg-muted" data-testid="loading">
      Loading channels…
    </p>

    <AppNotice v-else-if="loadError" data-testid="load-error">
      Channels could not be loaded.
      <button class="ml-2 font-semibold underline" @click="load">Retry</button>
    </AppNotice>

    <template v-else>
      <p
        v-if="!channels.length && formMode !== 'add'"
        class="text-sm text-fg-muted"
        data-testid="no-channels"
      >
        No channels yet. Add one so fans{{
          scopeType === 'global' ? '' : ' or players'
        }}
        get goals, kickoff and full time as they happen.
      </p>

      <ul v-if="channels.length" class="space-y-3">
        <ChannelRow
          v-for="channel in channels"
          :key="channel.id"
          :channel="channel"
          :name="channelName(channel)"
          :platform="platformOf(channel.platform)"
          :event-types="eventTypes"
          :busy="busyId === channel.id"
          @toggle="setEnabled(channel, $event)"
          @test="sendTest(channel)"
          @edit="openEdit(channel)"
          @remove="removing = channel"
        >
          <template v-if="formMode === channel.id" #default>
            <ChannelForm
              v-model="form"
              :platforms="platforms"
              :event-types="eventTypes"
              :scope-type="scopeType"
              :editing="true"
              :busy="busyId === channel.id"
              @submit="saveEdit(channel)"
              @cancel="closeForm"
              @open-guide="openGuide"
            />
          </template>
        </ChannelRow>
      </ul>

      <div
        v-if="formMode === 'add'"
        class="mt-3 rounded-lg border border-line bg-card p-4"
      >
        <p class="font-semibold text-fg">New channel</p>
        <ChannelForm
          v-model="form"
          :platforms="platforms"
          :event-types="eventTypes"
          :scope-type="scopeType"
          :editing="false"
          :busy="busyId === 'new'"
          @submit="create"
          @cancel="closeForm"
          @open-guide="openGuide"
        />
      </div>
      <AppButton
        v-else-if="formMode === null"
        variant="primary"
        class="mt-3"
        data-testid="add-channel"
        @click="openAdd"
      >
        Add a channel
      </AppButton>
    </template>
  </section>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import ConfirmModal from '@/components/ConfirmModal.vue';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import ChannelForm from '@/components/notifications/ChannelForm.vue';
import ChannelRow from '@/components/notifications/ChannelRow.vue';
import ChannelSetupGuide from '@/components/notifications/ChannelSetupGuide.vue';
import { inEventOrder } from '@/utils/channelText';

/**
 * Set up the chat channels for one scope (SB-1605): a squad (team + age
 * group), a club, or every match (admin). Several channels per scope, each
 * with its own platform, audience, events, invite link and pause switch.
 *
 * Platforms, their setup steps and validation patterns come from the adapter
 * registry, and event names from the API, so nothing here lists them.
 */
const props = defineProps({
  scopeType: {
    type: String,
    required: true,
    validator: v => ['club', 'team', 'global'].includes(v),
  },
  clubId: { type: Number, default: null },
  teamId: { type: Number, default: null },
  ageGroupId: { type: Number, default: null },
  heading: { type: String, default: '' },
});
const emit = defineEmits(['changed']);

// SB-1672: the setup guide, opened at the audience being set up (SB-1673).
const guide = ref(null);
const openGuide = ({ platform, audience } = {}) => {
  const tab = !platform ? 'start' : audience === 'players' ? 'players' : 'fans';
  guide.value = { tab, platform: platform || 'slack' };
};

const authStore = useAuthStore();
const api = () => `${getApiBaseUrl()}/api`;

const platforms = ref([]);
const eventTypes = ref([]);
const channels = ref([]);
const loading = ref(true);
const loadError = ref(false);
const busyId = ref(null);
const formMode = ref(null); // null | 'add' | channel id
const form = ref(null);
const flash = ref(null);

let flashTimer = null;
const showFlash = (kind, text) => {
  flash.value = { kind, text };
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => (flash.value = null), 6000);
};

const scopeQuery = () => {
  const params = new URLSearchParams({ scope_type: props.scopeType });
  if (props.scopeType === 'club') params.set('club_id', props.clubId);
  if (props.scopeType === 'team') {
    params.set('team_id', props.teamId);
    params.set('age_group_id', props.ageGroupId);
  }
  return params.toString();
};

const fetchChannels = async () => {
  channels.value =
    (await authStore.apiRequest(
      `${api()}/notification-channels?${scopeQuery()}`
    )) || [];
};

const load = async () => {
  loading.value = true;
  loadError.value = false;
  try {
    const [p, e] = await Promise.all([
      platforms.value.length
        ? platforms.value
        : authStore.apiRequest(`${api()}/notifications/platforms`),
      eventTypes.value.length
        ? eventTypes.value
        : authStore.apiRequest(`${api()}/notification-channels/event-types`),
      fetchChannels(),
    ]);
    platforms.value = p || [];
    eventTypes.value = e || [];
  } catch {
    loadError.value = true;
  } finally {
    loading.value = false;
  }
};

const platformOf = id => platforms.value.find(p => p.id === id);
const channelName = channel =>
  channel.label ||
  `${platformOf(channel.platform)?.label || channel.platform} channel`;

const blankForm = () => ({
  platform: platforms.value[0]?.id || '',
  audience: 'fans',
  label: '',
  destination: '',
  invite_url: '',
  eventsMode: 'all',
  events: [],
  post_as_threads: false,
});

const openAdd = () => {
  form.value = blankForm();
  formMode.value = 'add';
};

const openEdit = channel => {
  form.value = {
    platform: channel.platform,
    audience: channel.audience,
    label: channel.label || '',
    destination: '',
    invite_url: channel.invite_url || '',
    eventsMode: channel.event_types === null ? 'all' : 'some',
    events: [...(channel.event_types || [])],
    post_as_threads: Boolean(channel.post_as_threads),
  };
  formMode.value = channel.id;
};

const closeForm = () => {
  formMode.value = null;
  form.value = null;
};

// null = every event; [] = none. Never collapse the two.
const eventTypesOf = f =>
  f.eventsMode === 'all' ? null : inEventOrder(f.events, eventTypes.value);

const run = async (id, fn) => {
  busyId.value = id;
  try {
    await fn();
    return true;
  } catch (err) {
    showFlash('error', err.message || 'Something went wrong');
    return false;
  } finally {
    busyId.value = null;
  }
};

const changed = async () => {
  await fetchChannels().catch(() => {});
  emit('changed');
};

const create = async () => {
  const f = form.value;
  const body = {
    scope_type: props.scopeType,
    club_id: props.scopeType === 'club' ? props.clubId : null,
    team_id: props.scopeType === 'team' ? props.teamId : null,
    age_group_id: props.scopeType === 'team' ? props.ageGroupId : null,
    audience: props.scopeType === 'global' ? 'fans' : f.audience,
    platform: f.platform,
    destination: f.destination.trim(),
    label: f.label.trim() || null,
    invite_url: f.invite_url.trim() || null,
    event_types: eventTypesOf(f),
    post_as_threads: Boolean(f.post_as_threads),
  };
  const ok = await run('new', () =>
    authStore.apiRequest(`${api()}/notification-channels`, {
      method: 'POST',
      body: JSON.stringify(body),
    })
  );
  if (ok) {
    closeForm();
    showFlash('success', 'Channel added. Send a test to check it.');
    await changed();
  }
};

const saveEdit = async channel => {
  const f = form.value;
  const body = {
    label: f.label.trim() || null,
    invite_url: f.invite_url.trim() || null,
    event_types: eventTypesOf(f),
    post_as_threads: Boolean(f.post_as_threads),
  };
  if (f.destination.trim()) body.destination = f.destination.trim();
  const ok = await run(channel.id, () =>
    authStore.apiRequest(`${api()}/notification-channels/${channel.id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    })
  );
  if (ok) {
    closeForm();
    showFlash('success', 'Channel saved.');
    await changed();
  }
};

const setEnabled = async (channel, enabled) => {
  const ok = await run(channel.id, () =>
    authStore.apiRequest(`${api()}/notification-channels/${channel.id}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled }),
    })
  );
  if (ok)
    showFlash(
      'success',
      enabled ? 'Channel resumed.' : 'Channel paused. Its settings are kept.'
    );
  await changed();
};

const sendTest = async channel => {
  let result = null;
  await run(channel.id, async () => {
    result = await authStore.apiRequest(
      `${api()}/notification-channels/${channel.id}/test`,
      { method: 'POST' }
    );
  });
  if (!result) return;
  if (result.success)
    showFlash('success', 'Test message sent. Check the channel.');
  else showFlash('error', `Test failed: ${result.error || 'unknown error'}`);
};

// The channel "Remove" was pressed on, while its question is open.
const removing = ref(null);
const remove = async () => {
  const channel = removing.value;
  const ok = await run(channel.id, () =>
    authStore.apiRequest(`${api()}/notification-channels/${channel.id}`, {
      method: 'DELETE',
    })
  );
  removing.value = null;
  if (ok) {
    showFlash('success', 'Channel removed.');
    await changed();
  }
};

watch(
  () => [props.scopeType, props.clubId, props.teamId, props.ageGroupId],
  () => {
    closeForm();
    load();
  }
);

onMounted(load);
</script>
