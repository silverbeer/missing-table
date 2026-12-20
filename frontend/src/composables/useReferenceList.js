import { ref } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';

/**
 * A list a screen only reads, such as the seasons for a filter (SB-2253).
 * `list` is null until it arrives, and stays null when it does not: "not
 * known" is not "none", so a count from it shows "—" and not 0.
 */
export function useReferenceList(path) {
  const authStore = useAuthStore();
  const list = ref(null);
  // `query`, if given, goes after a ?. Resolves to whether the list arrived;
  // a failure keeps the list it had.
  const load = async (query = null) => {
    const q = query ? `?${query}` : '';
    try {
      list.value =
        (await authStore.apiRequest(`${getApiBaseUrl()}/api/${path}${q}`)) ||
        [];
      return true;
    } catch (err) {
      console.error(`Could not load ${path}:`, err);
      return false;
    }
  };
  return { list, load };
}
