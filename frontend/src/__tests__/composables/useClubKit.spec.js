import { beforeEach, describe, expect, it, vi } from 'vitest';
import { nextTick, ref } from 'vue';
import { flushPromises } from '@vue/test-utils';
import { useClubKit } from '@/composables/useClubKit';
import * as clubKit from '@/utils/clubKit';

const GREY = { primary_color: '#6B7280', secondary_color: '#374151' };
const IFA = { id: 1, primary_color: '#B38B00', secondary_color: '#1E3A8A' };
const CREST = { base: '#8B1A2B', trim: '#F4C20D', ink: '#FFFFFF' };

describe('useClubKit (SB-2231)', () => {
  let crest;
  beforeEach(() => {
    vi.restoreAllMocks();
    crest = vi.spyOn(clubKit, 'kitFromCrest').mockResolvedValue(CREST);
  });

  it("uses the club's own colours and never reads its crest", async () => {
    const { kitStyle } = useClubKit(ref({ ...IFA, logo_url: '/a.png' }));
    await flushPromises();
    expect(kitStyle.value).toEqual({
      '--club-fill': '#1E3A8A',
      '--club-ink': '#FFFFFF',
      '--club-trim': '#B38B00',
    });
    expect(crest).not.toHaveBeenCalled();
  });

  it('reads the crest of a club still on the seeded grey', async () => {
    const { kit } = useClubKit(ref({ ...GREY, logo_url: '/a.png' }));
    await flushPromises();
    expect(kit.value).toEqual(CREST);
  });

  it.each([
    ['no club', null],
    ['no colours and no crest', GREY],
  ])("is MT's own with %s", async (_, club) => {
    const { kit } = useClubKit(ref(club));
    await flushPromises();
    expect(kit.value).toEqual(clubKit.defaultKit());
  });

  it('a slow crest never paints over the club opened after it', async () => {
    let arrive;
    crest.mockReturnValue(new Promise(resolve => (arrive = resolve)));
    const club = ref({ ...GREY, logo_url: '/slow.png' });
    const { kit } = useClubKit(club);
    club.value = IFA;
    await nextTick();
    arrive(CREST);
    await flushPromises();
    expect(kit.value.base).toBe('#1E3A8A');
  });
});
