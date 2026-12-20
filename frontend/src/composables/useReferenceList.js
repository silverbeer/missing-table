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
  const load = async () => {
    try {
      list.value =
        (await authStore.apiRequest(`${getApiBaseUrl()}/api/${path}`)) || [];
    } catch (err) {
      console.error(`Could not load ${path}:`, err);
    }
  };
  return { list, load };
}
