/**
 * AdminPanel — `/admin/<section>` (SB-2173). The linked section opens if the
 * role sees it, else the first one it does; the section on screen is
 * reported for the address, marked when it is the one the panel opened on.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { shallowMount } from '@vue/test-utils';
import { ref } from 'vue';

let mockAuthStore;
vi.mock('@/stores/auth', () => ({ useAuthStore: () => mockAuthStore }));

const store = admin => ({
  userRole: ref(admin ? 'admin' : 'club_manager'),
  isAdmin: ref(admin),
  isClubManager: ref(!admin),
  getAuthHeaders: () => ({}),
});

const mountPanel = async props => {
  const { default: AdminPanel } = await import('@/components/AdminPanel.vue');
  return shallowMount(AdminPanel, { props });
};

beforeEach(() => {
  mockAuthStore = store(true);
});

describe('AdminPanel sections in the address (SB-2173)', () => {
  it('opens the linked section', async () => {
    const w = await mountPanel({ initialSection: 'teams' });
    expect(w.vm.currentSection).toBe('teams');
    expect(w.emitted('section-changed')[0]).toEqual(['teams', true]);
  });

  it('falls back to the first section for one that does not exist', async () => {
    const w = await mountPanel({ initialSection: 'nope' });
    const first = w.vm.adminSections[0].id;
    expect(w.vm.currentSection).toBe(first);
    expect(w.emitted('section-changed')[0]).toEqual([first, true]);
  });

  it('falls back for a section this role cannot see', async () => {
    mockAuthStore = store(false);
    const w = await mountPanel({ initialSection: 'users' });
    expect(w.vm.currentSection).not.toBe('users');
    expect(w.vm.adminSections.some(s => s.id === w.vm.currentSection)).toBe(
      true
    );
  });

  it('reports a section picked after that as a new one', async () => {
    const w = await mountPanel({ initialSection: 'teams' });
    w.vm.currentSection = 'clubs';
    await w.vm.$nextTick();
    expect(w.emitted('section-changed').at(-1)).toEqual(['clubs', false]);
  });
});
