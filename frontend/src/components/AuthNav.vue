<template>
  <nav
    class="relative z-nav border-b border-line bg-card shadow-xs"
    data-testid="main-nav"
  >
    <div
      class="container mx-auto flex items-center justify-between px-4 py-4 md:py-1"
    >
      <div>
        <img
          :src="logoSrc"
          alt="Missing Table"
          class="h-[72px] w-auto"
          data-testid="nav-brand"
        />
      </div>

      <div class="flex items-center gap-4 md:gap-6">
        <!-- No navigation links here - they're handled by tabs in App.vue -->

        <!-- Theme toggle (available to everyone, incl. logged-out) -->
        <button
          class="inline-flex h-11 w-11 items-center justify-center rounded-lg border border-line text-fg-muted transition-colors hover:bg-surface-alt hover:text-fg focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-brand-400"
          type="button"
          data-testid="theme-toggle"
          :aria-label="isDark ? 'Switch to light mode' : 'Switch to dark mode'"
          :aria-pressed="isDark"
          @click="toggleTheme"
        >
          <svg
            v-if="isDark"
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
            class="h-5 w-5"
            aria-hidden="true"
          >
            <circle cx="12" cy="12" r="4" />
            <path
              d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"
            />
          </svg>
          <svg
            v-else
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
            class="h-5 w-5"
            aria-hidden="true"
          >
            <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
          </svg>
        </button>

        <!-- Authenticated user menu -->
        <div
          v-if="authStore.isAuthenticated.value"
          ref="menu"
          class="relative"
          data-testid="user-menu"
          @keydown.esc="hideDropdown"
        >
          <button
            type="button"
            class="flex min-h-[44px] items-center gap-2 rounded-lg border border-line bg-surface-alt px-2 py-1 text-right transition-colors hover:bg-line focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-brand-400 md:px-4"
            :aria-expanded="showDropdown"
            data-testid="user-dropdown"
            @click="toggleDropdown"
          >
            <span class="flex flex-col items-end">
              <span
                class="text-[13px] font-semibold text-fg md:text-sm"
                data-testid="user-name"
              >
                {{ authStore.state.profile?.display_name || 'User' }}
              </span>
              <span
                class="text-[11px] font-medium uppercase tracking-wide md:text-xs"
                :class="roleClass"
                data-testid="user-role"
              >
                {{ formatRole(authStore.userRole) }}
              </span>
            </span>
            <span class="text-[11px] text-fg-muted" aria-hidden="true">▼</span>
          </button>

          <div
            v-if="showDropdown"
            class="absolute right-0 top-full z-10 mt-2 min-w-[170px] overflow-hidden rounded-lg border border-line bg-card shadow-lg"
            data-testid="dropdown-menu"
          >
            <button
              type="button"
              :class="[ITEM, 'text-fg']"
              data-testid="manager-roles-link"
              @click="openManagerRoles"
            >
              Manager roles
            </button>
            <button
              type="button"
              :class="[ITEM, 'font-medium text-danger']"
              data-testid="logout-button"
              @click="handleLogout"
            >
              Logout
            </button>
          </div>
        </div>

        <!-- Login button for non-authenticated users -->
        <AppButton
          v-else
          variant="primary"
          data-testid="nav-login-button"
          @click="showLogin"
        >
          Login
        </AppButton>
      </div>
    </div>

    <!-- Loading indicator -->
    <div
      v-if="authStore.state.loading"
      class="loading-bar absolute inset-x-0 bottom-0 h-[3px] bg-linear-to-r from-brand-500 to-brand-200"
      data-testid="loading-bar"
    ></div>
  </nav>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue';
import { useAuthStore } from '@/stores/auth';
import { useTheme } from '@/composables/useTheme';
import { useManagerRolesPage } from '@/composables/useManagerRolesPage';
import AppButton from '@/components/ui/AppButton.vue';
import logoLight from '@/assets/logo.png';
import logoDark from '@/assets/logo-dark.png';

const emit = defineEmits(['show-login', 'logout']);

const ITEM =
  'block min-h-[44px] w-full px-4 text-left transition-colors hover:bg-surface-alt focus-visible:bg-surface-alt';

const authStore = useAuthStore();
const { isDark, toggle: toggleTheme } = useTheme();
const logoSrc = computed(() => (isDark.value ? logoDark : logoLight));
const showDropdown = ref(false);
const menu = ref(null);

const roleClass = computed(() => {
  const role = authStore.userRole.value;
  return (
    {
      admin: 'text-danger',
      club_manager: 'text-brand-500 dark:text-brand-300',
      'team-manager': 'text-brand-500 dark:text-brand-300',
      team_manager: 'text-brand-500 dark:text-brand-300',
      'team-player': 'text-success',
      club_fan: 'text-fg-muted',
      'team-fan': 'text-fg-muted',
    }[role] || 'text-fg-muted'
  );
});

const formatRole = roleRef => {
  // Handle both ref and plain value
  const role = roleRef?.value ?? roleRef;

  // For club fans, show club name
  if (role === 'club_fan') {
    const clubName = authStore.state.profile?.club?.name;
    if (clubName) {
      return `${clubName} Fan`;
    }
    return 'Club Fan';
  }

  // For club managers, show club name
  if (role === 'club_manager') {
    const clubName = authStore.state.profile?.club?.name;
    if (clubName) {
      return `${clubName} Manager`;
    }
    return 'Club Manager';
  }

  // For players and fans, show team name instead of role
  if (role === 'team-player' || role === 'team-fan') {
    const teamName = authStore.state.profile?.team?.name;
    if (teamName) {
      return teamName;
    }
  }

  // For admin and manager, show role name
  const roleNames = {
    admin: 'Admin',
    'team-manager': 'Manager',
    team_manager: 'Manager',
    'team-player': 'Player',
    'team-fan': 'Fan',
  };
  return roleNames[role] || role;
};

const toggleDropdown = () => {
  showDropdown.value = !showDropdown.value;
};

const hideDropdown = () => {
  showDropdown.value = false;
};

const showLogin = () => {
  emit('show-login');
};

// SB-1799: what club and team managers do. Opens the shared overlay.
const managerRoles = useManagerRolesPage();
const openManagerRoles = () => {
  hideDropdown();
  managerRoles.open();
};

const handleLogout = async () => {
  hideDropdown();
  const result = await authStore.logout();
  if (result.success) {
    emit('logout');
  }
};

// Close dropdown when clicking outside
const handleClickOutside = event => {
  if (!menu.value?.contains(event.target)) {
    hideDropdown();
  }
};

onMounted(() => {
  document.addEventListener('click', handleClickOutside);
});

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside);
});
</script>

<style scoped>
.loading-bar {
  animation: loading 1.5s ease-in-out infinite;
}

@keyframes loading {
  0% {
    transform: translateX(-100%);
  }
  50% {
    transform: translateX(0%);
  }
  100% {
    transform: translateX(100%);
  }
}
</style>
