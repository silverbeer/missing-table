<template>
  <section
    class="mb-4 space-y-4 rounded-lg border border-line p-3"
    data-testid="access-panel"
  >
    <h4 class="text-[15px] font-semibold text-fg">Who's in</h4>

    <p v-if="loadError" :class="NOTE" data-testid="access-error">
      Requests are unavailable right now.
    </p>

    <template v-else>
      <div data-testid="requests-block">
        <p :class="TITLE">
          Requests<span v-if="requests.length"> ({{ requests.length }})</span>
        </p>
        <p v-if="!requests.length" :class="NOTE" data-testid="no-requests">
          No one is waiting.
        </p>
        <ul v-else class="space-y-2">
          <ListRow
            v-for="r in requests"
            :key="`${r.channel_id}-${r.user_id}`"
            :title="r.display_name || 'Someone'"
            :note="`${channelLabel(r)} · asked ${formatDate(r.requested_at)}`"
            :data-testid="`request-${r.user_id}`"
          >
            <AppButton
              variant="primary"
              :disabled="busy"
              data-testid="approve-btn"
              @click="decide(r, 'active')"
            >
              Approve
            </AppButton>
            <AppButton
              :disabled="busy"
              data-testid="deny-btn"
              @click="decide(r, 'denied')"
            >
              Deny
            </AppButton>
          </ListRow>
        </ul>
      </div>

      <!-- What to do on the platform after a decision -->
      <AppNotice v-if="notice" tone="warning" data-testid="platform-notice">
        {{ notice }}
      </AppNotice>
      <AppNotice v-if="actionError" data-testid="access-action-error">
        {{ actionError }}
      </AppNotice>

      <div data-testid="members-block">
        <p :class="TITLE">
          Members<span v-if="members.length"> ({{ members.length }})</span>
        </p>
        <p v-if="!members.length" :class="NOTE" data-testid="no-members">
          No one has been given a link yet.
        </p>
        <ul v-else class="space-y-2">
          <ListRow
            v-for="m in members"
            :key="`${m.channel_id}-${m.user_id}`"
            :title="m.display_name || 'Someone'"
            :note="`${channelLabel(m)} · ${sourceLabel(m.source)}`"
            :data-testid="`member-${m.user_id}`"
          >
            <AppButton
              :disabled="busy"
              data-testid="revoke-btn"
              @click="decide(m, 'revoked')"
            >
              Revoke
            </AppButton>
          </ListRow>
        </ul>
      </div>

      <div v-if="fanChannels.length" data-testid="invite-block">
        <p :class="TITLE">Invite a fan</p>
        <div class="flex flex-wrap items-center gap-2">
          <AppSelect
            v-if="fanChannels.length > 1"
            v-model="inviteChannelId"
            aria-label="Channel"
            data-testid="invite-channel"
          >
            <option v-for="c in fanChannels" :key="c.id" :value="c.id">
              {{ channelLabel(c) }}
            </option>
          </AppSelect>
          <AppSelect
            v-model="inviteUserId"
            :disabled="!candidates.length"
            aria-label="Fan"
            data-testid="invite-person"
          >
            <option value="">
              {{ candidates.length ? 'Choose a fan' : 'No fans to invite' }}
            </option>
            <option v-for="p in candidates" :key="p.user_id" :value="p.user_id">
              {{ p.display_name || 'Unnamed fan' }}
            </option>
          </AppSelect>
          <AppButton
            variant="primary"
            :disabled="busy || !inviteUserId"
            data-testid="invite-btn"
            @click="invite"
          >
            Invite
          </AppButton>
        </div>
        <p :class="[NOTE, 'mt-1.5']">
          They will see the invite link on their profile. Only fans of this club
          who don't have access yet are listed.
        </p>
      </div>
    </template>
  </section>
</template>

<script setup>
/**
 * A manager's review of a team's chat channels (SB-1671): pending requests to
 * approve or deny, members to revoke, and fans to invite.
 *
 * Missing Table only decides who sees a channel's invite link. Admitting or
 * removing someone in Slack, Discord or Telegram is still the manager's job,
 * so every decision ends with what to do there.
 */
import { computed, onMounted, ref, watch } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import AppButton from '@/components/ui/AppButton.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import ListRow from './ListRow.vue';

const TITLE = 'mb-1.5 text-[13px] font-semibold text-fg';
const NOTE = 'text-[13px] text-fg-muted';

const props = defineProps({
  teamId: { type: Number, required: true },
  // The team's squad fan channels with an invite link: { id, platform,
  // platform_label, age_group_name }. Inviting to a channel without a link
  // would give the fan nothing to open.
  fanChannels: { type: Array, default: () => [] },
});
const emit = defineEmits(['changed']);

const authStore = useAuthStore();
const base = () => `${getApiBaseUrl()}/api`;

const requests = ref([]);
const members = ref([]);
const candidates = ref([]);
const loadError = ref(false);
const busy = ref(false);
const notice = ref('');
const actionError = ref('');
const inviteChannelId = ref(null);
const inviteUserId = ref('');

const PLATFORM_LABELS = {
  slack: 'Slack',
  discord: 'Discord',
  telegram: 'Telegram',
};
const platformName = p => PLATFORM_LABELS[p] || p;

// The step on the platform that MT cannot do for the manager.
const AFTER_APPROVE = {
  slack: name =>
    `Now add ${name} to the private Slack channel. The invite link only gets them into the workspace.`,
  discord: name =>
    `Now give ${name} the squad's role in Discord. The invite link only gets them into the server.`,
  telegram: name =>
    `If your Telegram link asks for approval, approve ${name} in Telegram when they ask to join.`,
};

const channelLabel = row => {
  const squad = row.age_group_name || 'Team';
  const audience = row.audience === 'players' ? 'players' : 'fans';
  return `${squad} ${audience} · ${row.platform_label || platformName(row.platform)}`;
};

const sourceLabel = source =>
  ({
    request: 'approved request',
    invite: 'invited',
    eligible: 'joined',
  })[source] || 'has access';

const formatDate = iso => {
  if (!iso) return '';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ''
    : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
};

const fanChannelIds = computed(() => props.fanChannels.map(c => c.id));

const load = async () => {
  loadError.value = false;
  try {
    const q = `?team_id=${props.teamId}`;
    const [reqs, mems] = await Promise.all([
      authStore.apiRequest(`${base()}/channels/requests${q}`),
      authStore.apiRequest(`${base()}/channels/members${q}`),
    ]);
    requests.value = reqs || [];
    members.value = mems || [];
  } catch {
    loadError.value = true;
  }
};

const loadCandidates = async () => {
  inviteUserId.value = '';
  candidates.value = [];
  if (!inviteChannelId.value) return;
  try {
    candidates.value =
      (await authStore.apiRequest(
        `${base()}/channels/${inviteChannelId.value}/candidates`
      )) || [];
  } catch {
    candidates.value = [];
  }
};

const decide = async (row, status) => {
  busy.value = true;
  notice.value = '';
  actionError.value = '';
  const name = row.display_name || 'them';
  try {
    await authStore.apiRequest(
      `${base()}/channels/${row.channel_id}/members/${row.user_id}`,
      { method: 'PUT', body: JSON.stringify({ status }) }
    );
    if (status === 'active') {
      notice.value = (AFTER_APPROVE[row.platform] || (() => ''))(name);
    } else if (status === 'revoked') {
      notice.value = `${name} no longer sees the link. If they already joined, remove them in ${platformName(row.platform)} too.`;
    }
    await Promise.all([load(), loadCandidates()]);
    emit('changed');
  } catch (err) {
    actionError.value = err.message || 'Something went wrong';
  } finally {
    busy.value = false;
  }
};

const invite = async () => {
  const channel = props.fanChannels.find(c => c.id === inviteChannelId.value);
  const person = candidates.value.find(p => p.user_id === inviteUserId.value);
  if (!channel || !person) return;
  await decide(
    {
      channel_id: channel.id,
      user_id: person.user_id,
      display_name: person.display_name,
      platform: channel.platform,
    },
    'active'
  );
};

watch(
  fanChannelIds,
  ids => {
    if (!ids.includes(inviteChannelId.value)) {
      inviteChannelId.value = ids[0] ?? null;
    }
  },
  { immediate: true }
);
watch(inviteChannelId, loadCandidates);
watch(() => props.teamId, load);
onMounted(() => {
  load();
  loadCandidates();
});
</script>
