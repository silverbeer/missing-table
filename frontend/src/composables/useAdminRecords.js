/**
 * A list an admin adds to, edits and deletes from (SB-2253): seasons, age
 * groups, leagues, divisions, clubs. Holds the records, the form that is open
 * and what went wrong, and talks to `/api/<path>`.
 *
 * A failed load is `error`. A failed save is `formError`, shown in the dialog,
 * which stays open with what was typed. A failed delete is told.
 */
import { computed, ref } from 'vue';
import { getApiBaseUrl } from '@/config/api';
import { useAuthStore } from '@/stores/auth';
import { ask, tell } from '@/composables/useMessages';

/**
 * - `noun`, `blank`: what one is called, and the empty form.
 * - `query`: added to the list's address only.
 * - `toForm`: the form for an existing record, when it is not the record.
 * - `beforeSave(form, id)`: first, what has to be there already (a logo).
 * - `deleteNote`: what deleting one does to everything else.
 */
export function useAdminRecords(
  path,
  {
    noun,
    blank,
    query = '',
    toForm = record => ({ ...record }),
    beforeSave = null,
    deleteNote = '',
  }
) {
  const authStore = useAuthStore();
  const url = `${getApiBaseUrl()}/api/${path}`;

  const records = ref([]);
  const loading = ref(true);
  const error = ref(null);
  // null: no dialog. A new record has no `editing`.
  const form = ref(null);
  const editing = ref(null);
  const saving = ref(false);
  const formError = ref('');

  const load = async () => {
    loading.value = !records.value.length;
    error.value = null;
    try {
      records.value = (await authStore.apiRequest(url + query)) || [];
    } catch (err) {
      error.value = err.message;
    } finally {
      loading.value = false;
    }
  };

  const open = record => {
    editing.value = record || null;
    form.value = { ...blank, ...(record && toForm(record)) };
    formError.value = '';
  };

  const close = () => {
    form.value = null;
    editing.value = null;
  };

  const save = async () => {
    saving.value = true;
    formError.value = '';
    try {
      await beforeSave?.(form.value, editing.value?.id);
      await authStore.apiRequest(
        editing.value ? `${url}/${editing.value.id}` : url,
        {
          method: editing.value ? 'PUT' : 'POST',
          body: JSON.stringify(form.value),
        }
      );
      close();
      await load();
    } catch (err) {
      formError.value = err.message || `Could not save the ${noun}.`;
    } finally {
      saving.value = false;
    }
  };

  const remove = async record => {
    const yes = await ask({
      title: `Delete ${noun}?`,
      message: `"${record.name}" will be deleted. ${deleteNote}`.trim(),
      confirmText: 'Delete',
      danger: true,
    });
    if (!yes) return;
    try {
      await authStore.apiRequest(`${url}/${record.id}`, { method: 'DELETE' });
      await load();
    } catch (err) {
      tell(err.message || `Could not delete the ${noun}.`, 'danger');
    }
  };

  return {
    records,
    loading,
    error,
    load,
    form,
    editing,
    saving,
    formError,
    dialogTitle: computed(() =>
      editing.value ? `Edit ${noun}` : `Add ${noun}`
    ),
    open,
    close,
    save,
    remove,
  };
}
