<template>
  <AppCard
    v-if="loaded"
    id="team-channels"
    class="mt-3 sm:mt-6"
    data-testid="team-channels-card"
  >
    <h3 class="text-base font-bold" data-testid="channels-title">
      Community channels{{ clubName ? ` for ${clubName}` : '' }}
    </h3>
    <p
      class="mb-3 mt-1 text-[13px] text-fg-muted"
      data-testid="channels-community-note"
    >
      Run by your club's managers, not by Missing Table. MT only posts match
      updates. Invite links can be passed on, so anyone with one can join.
    </p>

    <p
      v-if="loadError"
      class="text-sm text-fg-muted"
      data-testid="channels-error"
    >
      Channels are unavailable right now.
    </p>

    <ul
      v-else-if="channels.length"
      class="space-y-2.5"
      data-testid="channel-list"
    >
      <ListRow
        v-for="channel in channels"
        :key="channel.id"
        :title="scopeLabel(channel)"
        :note="`${audienceLabel(channel)} · ${channel.platform_label}`"
        :data-testid="`channel-${channel.id}`"
      >
        <template v-if="channel.age_note" #more>
          <p
            class="text-xs italic text-fg-muted"
            data-testid="channel-age-note"
          >
            {{ channel.age_note }}
          </p>
        </template>
        <!-- MT cannot tell whether someone used the link, so this is never
               "Joined": only that the link is theirs to open. -->
        <AppButton
          v-if="channel.state === 'member' && channel.invite_url"
          :href="channel.invite_url"
          target="_blank"
          rel="noopener noreferrer"
          variant="primary"
          data-testid="open-link"
        >
          Open in {{ channel.platform_label }}
        </AppButton>
        <AppButton
          v-else-if="channel.state === 'can_join'"
          variant="primary"
          :disabled="busyId === channel.id"
          data-testid="join-btn"
          @click="act(channel, 'join')"
        >
          Join
        </AppButton>
        <AppButton
          v-else-if="channel.state === 'can_request'"
          variant="primary"
          :disabled="busyId === channel.id"
          data-testid="request-btn"
          @click="act(channel, 'request')"
        >
          Request invite
        </AppButton>
        <template v-else-if="channel.state === 'requested'">
          <span class="text-[13px] text-fg-muted" data-testid="pending">
            Request pending
          </span>
          <AppButton
            variant="quiet"
            :disabled="busyId === channel.id"
            data-testid="withdraw-btn"
            @click="withdraw(channel)"
          >
            Withdraw
          </AppButton>
        </template>
        <span
          v-else
          class="text-[13px] text-fg-muted"
          data-testid="ask-manager"
        >
          Ask a manager about this channel
        </span>
      </ListRow>
    </ul>

    <p v-else-if="!hasTeam" class="text-sm text-fg-muted" data-testid="no-team">
      Channels show up here once you belong to a club or team.
    </p>

    <p
      v-else-if="managed === false"
      class="text-sm text-fg-muted"
      data-testid="unclaimed"
    >
      No one manages this team on MissingTable yet, so it has no chat channels.
      If you are its manager, ask for an invite to claim it.
    </p>

    <p
      v-else-if="canManage"
      class="text-sm text-fg-muted"
      data-testid="manager-empty"
    >
      No chat channels to join yet. A channel appears here once it has an invite
      link{{
        canSetUp
          ? '.'
          : teamId && squads
            ? ", and this team isn't registered in an age group yet."
            : ": set channels up from your team's page, or the club ones from your profile."
      }}
    </p>

    <p
      v-else-if="awaitingLink"
      class="text-sm text-fg-muted"
      data-testid="awaiting-link"
    >
      Your club's chat channels are being set up. Check back soon.
    </p>

    <p v-else class="text-sm text-fg-muted" data-testid="member-empty">
      No chat channels yet. Ask your team manager to set one up.
    </p>

    <AppNotice v-if="actionError" class="mt-2.5" data-testid="action-error">
      {{ actionError }}
    </AppNotice>

    <!-- SB-1605: the team manager's way in. The server says who may manage. -->
    <div v-if="canSetUp" class="mt-4 border-t border-line pt-4">
      <AppButton
        v-if="!managing"
        variant="secondary"
        data-testid="manage-btn"
        @click="managing = true"
      >
        Manage chat channels
        <span
          v-if="pendingCount"
          class="rounded-full bg-danger-solid px-2 py-0.5 text-xs text-white"
          data-testid="pending-badge"
        >
          {{ pendingCount }} {{ pendingCount === 1 ? 'request' : 'requests' }}
        </span>
      </AppButton>
      <template v-else>
        <AppField
          v-if="squads.length > 1"
          label="Squad"
          :for="squadPickerId"
          class="mb-3"
        >
          <AppSelect
            :id="squadPickerId"
            v-model="squadId"
            data-testid="squad-picker"
          >
            <option v-for="s in squads" :key="s.id" :value="s.id">
              {{ s.name }}
            </option>
          </AppSelect>
        </AppField>
        <ChannelAccessPanel
          :team-id="teamId"
          :fan-channels="squadFanChannels"
          @changed="load"
        />
        <ChannelManager
          scope-type="team"
          :team-id="teamId"
          :age-group-id="squadId"
          :heading="`${squadName} chat channels`"
          @changed="load"
        />
        <AppButton
          variant="quiet"
          class="mt-3"
          data-testid="manage-done"
          @click="managing = false"
        >
          Done
        </AppButton>
      </template>
    </div>
  </AppCard>
</template>

<script>
import { computed, ref, useId, watch, onMounted } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { getApiBaseUrl } from '@/config/api';
import AppButton from '@/components/ui/AppButton.vue';
import AppCard from '@/components/ui/AppCard.vue';
import AppField from '@/components/ui/AppField.vue';
import AppNotice from '@/components/ui/AppNotice.vue';
import AppSelect from '@/components/ui/AppSelect.vue';
import ListRow from '@/components/notifications/ListRow.vue';
import ChannelManager from '@/components/notifications/ChannelManager.vue';
import ChannelAccessPanel from '@/components/notifications/ChannelAccessPanel.vue';

/**
 * The chat channels a viewer may join (SB-1609), from /api/me/channels.
 *
 * The server decides everything: which channels exist for this viewer (fans
 * never see player channels, players never see fan or club fan channels, U13
 * has none), and each one's state. Platform names come from the response, so
 * a new platform needs no change here.
 *
 * With `teamId` (the My Club page) it shows that team's channels; without, the
 * viewer's own team and club. With `teamId`, a manager can also set up each
 * squad's channels here: the server lists the team's age groups, and
 * `ageGroupId`, when the page knows one, is picked first.
 */
export default {
  name: 'TeamChannelsCard',
  components: {
    AppButton,
    AppCard,
    AppField,
    AppNotice,
    AppSelect,
    ChannelManager,
    ChannelAccessPanel,
    ListRow,
  },
  props: {
    teamId: { type: Number, default: null },
    ageGroupId: { type: Number, default: null },
  },
  setup(props) {
    const authStore = useAuthStore();
    const loaded = ref(false);
    const loadError = ref(false);
    const channels = ref([]);
    const hasTeam = ref(false);
    const managed = ref(null);
    const canManage = ref(false);
    const clubName = ref(null);
    const busyId = ref(null);
    const actionError = ref('');
    const managing = ref(false);
    // The team's squads, sent only to someone who can manage it. null = not
    // sent (or unknown); [] = registered in no age group.
    const squads = ref(null);
    // SB-1671: enabled channels the viewer could see once they get an invite
    // link, and the manager's pending request count.
    const awaitingLink = ref(0);
    const pendingCount = ref(0);
    const squadPickerId = useId();
    const squadId = ref(null);
    const squadName = computed(
      () => squads.value?.find(s => s.id === squadId.value)?.name || 'Squad'
    );
    const canSetUp = computed(
      () => canManage.value && Boolean(props.teamId && squads.value?.length)
    );

    const base = () => `${getApiBaseUrl()}/api`;

    const load = async () => {
      loadError.value = false;
      try {
        const query = props.teamId ? `?team_id=${props.teamId}` : '';
        const data = await authStore.apiRequest(
          `${base()}/me/channels${query}`
        );
        channels.value = data?.channels || [];
        clubName.value = data?.club_name || null;
        hasTeam.value = Boolean(data?.has_team);
        managed.value = data?.managed ?? null;
        canManage.value = Boolean(data?.can_manage);
        squads.value = data?.age_groups ?? null;
        awaitingLink.value = data?.awaiting_link || 0;
        const ids = (squads.value || []).map(s => s.id);
        if (!ids.includes(squadId.value)) {
          squadId.value = ids.includes(props.ageGroupId)
            ? props.ageGroupId
            : (ids[0] ?? null);
        }
      } catch {
        loadError.value = true;
      } finally {
        loaded.value = true;
      }
      await loadPending();
    };

    // The badge on "Manage chat channels". A failure just hides it.
    const loadPending = async () => {
      if (!canSetUp.value) {
        pendingCount.value = 0;
        return;
      }
      try {
        const reqs = await authStore.apiRequest(
          `${base()}/channels/requests?team_id=${props.teamId}`
        );
        pendingCount.value = (reqs || []).length;
      } catch {
        pendingCount.value = 0;
      }
    };

    // This team's squad fan channels a fan could be invited to.
    const squadFanChannels = computed(() =>
      channels.value.filter(
        c =>
          c.scope_type === 'team' &&
          c.audience === 'fans' &&
          c.team_id === props.teamId
      )
    );

    const replace = updated => {
      channels.value = channels.value.map(c =>
        c.id === updated.id ? updated : c
      );
    };

    const act = async (channel, action) => {
      actionError.value = '';
      busyId.value = channel.id;
      try {
        const updated = await authStore.apiRequest(
          `${base()}/channels/${channel.id}/${action}`,
          { method: 'POST' }
        );
        if (updated) replace(updated);
      } catch (err) {
        actionError.value = err.message || 'Something went wrong';
        await load();
      } finally {
        busyId.value = null;
      }
    };

    const withdraw = async channel => {
      actionError.value = '';
      busyId.value = channel.id;
      try {
        await authStore.apiRequest(`${base()}/channels/${channel.id}/request`, {
          method: 'DELETE',
        });
        replace({ ...channel, state: 'can_request' });
      } catch (err) {
        actionError.value = err.message || 'Something went wrong';
        await load();
      } finally {
        busyId.value = null;
      }
    };

    const scopeLabel = channel =>
      channel.scope_type === 'club' ? 'Club' : channel.age_group_name || 'Team';

    const audienceLabel = channel =>
      channel.audience === 'players' ? 'Players' : 'Fans';

    onMounted(load);
    watch(() => props.teamId, load);

    return {
      loaded,
      loadError,
      channels,
      hasTeam,
      managed,
      canManage,
      clubName,
      busyId,
      actionError,
      managing,
      squads,
      squadPickerId,
      squadId,
      squadName,
      canSetUp,
      awaitingLink,
      pendingCount,
      squadFanChannels,
      load,
      act,
      withdraw,
      scopeLabel,
      audienceLabel,
    };
  },
};
</script>
