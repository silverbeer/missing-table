<template>
  <div>
    <SearchSelect
      ref="searchSelectRef"
      :model-value="modelValue"
      :options="options"
      :hidden-count="found.length - shown.length"
      :get-option-id="getOptionId"
      :get-option-label="getOptionLabel"
      :get-option-test-id="opt => opt.kind"
      :resolve-option="resolveOption"
      :has-leading="opt => !!opt.team.club?.logo_url"
      :pending-label="createName"
      :placeholder="placeholder"
      :clear-label="clearLabel"
      :label="label"
      :input-id="inputId"
      :required="required && !createName"
      :disabled="disabled"
      empty-text="No teams to choose from yet."
      testid-prefix="team-combobox"
      @update:model-value="onSelect"
      @update:query="query = $event"
      @change="onChange"
    >
      <template #leading="{ option }">
        <ClubLogo
          :logo-url="option.team.club?.logo_url || ''"
          :name="option.team.name"
          size="xs"
        />
      </template>

      <template #option="{ option }">
        <span v-if="option.kind === 'create'" class="text-sm text-fg"
          >＋ Create new team “{{ query.trim() }}”</span
        >
        <template v-else>
          <span class="flex min-w-0 items-center gap-2">
            <span class="flex w-6 shrink-0 justify-center">
              <ClubLogo
                :logo-url="option.team.club?.logo_url || ''"
                :name="option.team.name"
                size="xs"
              />
            </span>
            <span class="flex min-w-0 flex-col">
              <span
                class="truncate text-sm text-fg"
                data-testid="team-combobox-name"
                >{{ teamLabel(option.team) }}</span
              >
              <span
                v-if="clubNote(option.team)"
                class="truncate text-xs text-fg-muted"
                data-testid="team-combobox-club"
                >{{ clubNote(option.team) }}</span
              >
            </span>
          </span>
          <span class="flex shrink-0 items-center gap-1">
            <span
              v-if="otherAgeGroup(option.team)"
              class="rounded bg-amber-50 px-1.5 py-0.5 text-xs text-amber-700 dark:bg-amber-500/15 dark:text-amber-300"
              data-testid="team-combobox-other-age-group"
            >
              other age group
            </span>
            <span
              v-if="!labelFormatter && badgeFor(option.team)"
              class="rounded px-1.5 py-0.5 text-xs"
              :class="
                badgeFor(option.team) === 'tournament'
                  ? 'bg-line/60 text-fg-muted'
                  : 'bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300'
              "
            >
              {{ badgeFor(option.team) }}
            </span>
          </span>
        </template>
      </template>
    </SearchSelect>

    <p
      v-if="createName"
      class="mt-1 text-xs text-amber-600 dark:text-amber-400"
      data-testid="team-combobox-create-pending"
    >
      ＋ Will create new team “{{ createName }}”
    </p>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import ClubLogo from '@/components/shared/ClubLogo.vue';
import {
  capOptions,
  normalise,
  sameId,
  searchItems,
} from '@/utils/pickerSearch';
import SearchSelect from './SearchSelect.vue';

/**
 * The team picker (SB-817, SB-964, SB-2230): search by team name, club or city.
 * Use it wherever someone chooses a team. `clearLabel` adds a "none" row, such
 * as "No team".
 *
 * With `allowCreate`, a team MT has never seen can be added, but only through
 * an explicit "Create new team" row, so a typo cannot add a duplicate.
 *
 *   v-model            -> selected team id (null when nothing is picked)
 *   v-model:createName -> name to create (empty unless the create row is chosen)
 * At most one of the two is set.
 */
const props = defineProps({
  modelValue: { type: [Number, String], default: null },
  createName: { type: String, default: '' },
  teams: { type: Array, default: () => [] },
  // Teams outside the match's age group, for one that may play up (SB-1443).
  // Listed after `teams` and flagged.
  otherTeams: { type: Array, default: () => [] },
  // When set, only teams mapped to this age group are offered.
  ageGroupId: { type: Number, default: null },
  // Search past the age group: once something is typed, teams from other age
  // groups follow the in-group matches, flagged. The unsearched list stays
  // in-group.
  includeOtherAgeGroups: { type: Boolean, default: false },
  allowCreate: { type: Boolean, default: false },
  placeholder: { type: String, default: 'Search teams…' },
  clearLabel: { type: String, default: '' },
  label: { type: String, default: '' },
  inputId: { type: String, default: undefined },
  required: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  maxOptions: { type: Number, default: 50 },
  // Replaces the plain team name and its league badge with a richer label, such
  // as "Team (League - Division)" where a club fields one name in two leagues.
  labelFormatter: { type: Function, default: null },
});

const emit = defineEmits(['update:modelValue', 'update:createName', 'change']);

// The create row has no team id of its own.
const CREATE_ID = '__create__';

const query = ref('');
const searchSelectRef = ref(null);

// A team with no league is a lightweight row made for a tournament opponent.
// Flag it, so it is not mistaken for the club team of the same name. A list
// that does not say anything about leagues gets no badge.
const badgeFor = team =>
  team.league_name || (team.league_id === null ? 'tournament' : '');

const teamLabel = team =>
  props.labelFormatter ? props.labelFormatter(team) : team.name;

// The club, when the team's own name does not already say it.
const clubNote = team => {
  const club = team.club?.name;
  return club && !normalise(team.name).includes(normalise(club)) ? club : '';
};

const inAgeGroup = team => {
  if (props.ageGroupId == null) return true;
  const ids =
    team.age_group_ids ||
    (team.age_groups || []).map(a => (typeof a === 'object' ? a.id : a));
  // A team with no age-group data recorded is not excluded: filtering it out
  // would hide real opponents whose mappings we do not have here.
  if (!ids || !ids.length) return true;
  return ids.includes(props.ageGroupId);
};

const everyTeam = computed(() => [...props.teams, ...props.otherTeams]);
const otherIds = computed(() => new Set(props.otherTeams.map(t => t.id)));
const otherAgeGroup = team =>
  otherIds.value.has(team.id) ||
  (props.includeOtherAgeGroups && !inAgeGroup(team));

const searchIn = teams =>
  searchItems(teams, query.value, {
    textOf: t =>
      [t.name, t.club?.name, t.city, props.labelFormatter && teamLabel(t)]
        .filter(Boolean)
        .join(' '),
  });

const found = computed(() => {
  const list = searchIn(props.teams.filter(inAgeGroup));
  if (props.includeOtherAgeGroups && query.value.trim()) {
    list.push(...searchIn(props.teams.filter(t => !inAgeGroup(t))));
  }
  list.push(...searchIn(props.otherTeams));
  return list;
});
const shown = computed(() =>
  capOptions(
    found.value,
    props.maxOptions,
    query.value.trim() ? null : props.modelValue
  )
);

const exactMatch = computed(() => {
  const q = normalise(query.value);
  return q && everyTeam.value.some(t => normalise(t.name) === q);
});

const options = computed(() => {
  const opts = shown.value.map(team => ({ kind: 'option', team }));
  if (props.allowCreate && query.value.trim() && !exactMatch.value) {
    opts.push({ kind: 'create' });
  }
  return opts;
});

const resolveOption = id => {
  const team = everyTeam.value.find(t => sameId(t.id, id));
  return team ? { kind: 'option', team } : null;
};
const getOptionId = opt => (opt.kind === 'create' ? CREATE_ID : opt.team.id);
// In the closed field there is no second line, so "2012 Red" names its club.
const fieldLabel = team =>
  props.labelFormatter || !clubNote(team)
    ? teamLabel(team)
    : `${team.name} · ${clubNote(team)}`;
const getOptionLabel = opt =>
  opt.kind === 'create' ? query.value.trim() : fieldLabel(opt.team);

const onSelect = id => {
  const creating = id === CREATE_ID;
  emit('update:createName', creating ? query.value.trim() : '');
  emit('update:modelValue', creating ? null : id);
};
const onChange = id => emit('change', id === CREATE_ID ? null : id);

defineExpose({ focus: () => searchSelectRef.value?.focus() });
</script>
