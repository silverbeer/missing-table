import { computed, ref, watch } from 'vue';
import { brandedKit, defaultKit, kitFromCrest } from '@/utils/clubKit';

/**
 * A club's colours for a page that wears them: My Club and My Profile
 * (SB-2231). `club` is a ref or getter. The club's own colours come first, then
 * its crest's, then MT's, which an account with no club gets too.
 *
 * Put `kitStyle` on the page's root. Inside it use `--club-fill` behind
 * `--club-ink`, and `--club-trim` for an edge. `AppButton` primary and a
 * selected `AppChip` pick them up by themselves. A club's colour is never safe
 * as text on a card, so do not use it as one.
 */
export function useClubKit(club) {
  const kit = ref(defaultKit());
  let request = 0;
  watch(
    club,
    async now => {
      const mine = ++request;
      const own = brandedKit(now);
      kit.value = own || defaultKit();
      if (own || !now?.logo_url) return;
      const fromCrest = await kitFromCrest(now.logo_url);
      if (fromCrest && mine === request) kit.value = fromCrest;
    },
    { immediate: true }
  );
  const kitStyle = computed(() => ({
    '--club-fill': kit.value.base,
    '--club-ink': kit.value.ink,
    '--club-trim': kit.value.trim,
  }));
  return { kit, kitStyle };
}
