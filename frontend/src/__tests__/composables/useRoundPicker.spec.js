import { describe, expect, it } from 'vitest';
import { nextTick, ref } from 'vue';
import { useRoundPicker } from '@/composables/useRoundPicker';

const U14 = { id: 2, name: 'U14' };
const U15 = { id: 3, name: 'U15' };
const m = (id, age_group, tournament_group, tournament_round = 'final') => ({
  id,
  age_group,
  tournament_group,
  tournament_round,
});
const isFinal = x => x.tournament_round === 'final';

describe('useRoundPicker', () => {
  it('opens on the first age group and group, and shows only those', () => {
    const picker = useRoundPicker(
      ref([
        m(1, U15, 'B'),
        m(2, U14, 'B'),
        m(3, U14, 'A'),
        m(4, U14, 'A', 'x'),
      ]),
      isFinal
    );
    expect(picker.ageGroupId.value).toBe(2);
    expect(picker.group.value).toBe('A');
    expect(picker.matches.value.map(x => x.id)).toEqual([3]);
  });

  it('is not offered, and picks nothing, with none of its rounds', () => {
    const picker = useRoundPicker(ref([m(1, U14, 'A', 'x')]), isFinal);
    expect(picker.isOffered.value).toBe(false);
    expect(picker.ageGroupId.value).toBeNull();
  });

  it('falls back when the new age group lacks the group', async () => {
    const picker = useRoundPicker(
      ref([m(1, U14, 'A'), m(2, U15, 'B')]),
      isFinal
    );
    picker.ageGroupId.value = 3;
    await nextTick();
    expect(picker.group.value).toBe('B');
  });

  it('does not keep another tournament’s age group', async () => {
    const matches = ref([m(1, U14, 'A')]);
    const picker = useRoundPicker(matches, isFinal);
    matches.value = [m(2, U15, 'B')];
    await nextTick();
    expect(picker.ageGroupId.value).toBe(3);
    expect(picker.matches.value.map(x => x.id)).toEqual([2]);
  });
});
