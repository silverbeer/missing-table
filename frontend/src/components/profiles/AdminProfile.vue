<template>
  <BaseProfile title="Administrator Dashboard" @logout="$emit('logout')">
    <template #profile-fields>
      <div class="info-group">
        <label>Admin Level:</label>
        <span class="admin-level">Super Administrator</span>
      </div>
      <div class="info-group">
        <label>Permissions:</label>
        <span class="permissions">Full System Access</span>
      </div>
    </template>

    <template #profile-sections>
      <!-- Admin Management Section -->
      <div class="admin-section">
        <h3>Administrative Functions</h3>
        <div class="admin-grid">
          <div
            class="admin-card"
            @click="showUserManagement = !showUserManagement"
          >
            <div class="card-icon">👥</div>
            <h4>User Management</h4>
            <p>Manage user roles and permissions</p>
          </div>

          <div class="admin-card" @click="navigateToAdmin">
            <div class="card-icon">⚙️</div>
            <h4>System Administration</h4>
            <p>Manage teams, matches, and leagues</p>
          </div>

          <div class="admin-card">
            <div class="card-icon">📊</div>
            <h4>Analytics</h4>
            <p>View system statistics and reports</p>
          </div>

          <div class="admin-card">
            <div class="card-icon">🛠️</div>
            <h4>System Settings</h4>
            <p>Configure application settings</p>
          </div>
        </div>
      </div>

      <!-- User Management Panel -->
      <div v-if="showUserManagement" class="user-management-section">
        <div class="section-header">
          <h3>User Management</h3>
          <button @click="showUserManagement = false" class="close-btn">
            ×
          </button>
        </div>

        <div v-if="loadingUsers" class="loading">Loading users...</div>
        <div v-else class="users-grid">
          <div v-for="user in users" :key="user.id" class="user-card">
            <div class="user-avatar">
              {{
                getInitials(user.display_name || user.username || user.email)
              }}
            </div>
            <div class="user-details">
              <h4>{{ user.display_name || user.username || 'No name' }}</h4>
              <div class="user-info">
                <p v-if="user.username" class="user-username">
                  <span class="info-label">Username:</span> @{{ user.username }}
                </p>
                <p v-if="user.email" class="user-email">
                  <span class="info-label">Email:</span> {{ user.email }}
                </p>
                <p v-if="!user.username && !user.email" class="user-email">
                  <span class="info-label">No contact info</span>
                </p>
              </div>
              <span class="role-badge" :class="getRoleClass(user.role)">
                {{ formatRole(user.role) }}
              </span>
              <div v-if="user.team" class="user-team">
                <span class="info-label">Team:</span> {{ user.team.name }}
              </div>
              <div v-if="user.created_at" class="user-created">
                <span class="info-label">Joined:</span>
                {{ formatDate(user.created_at) }}
              </div>
            </div>
            <div class="user-actions">
              <button
                @click="openEditModal(user)"
                class="edit-btn"
                title="Edit user"
              >
                ✏️
              </button>
              <select
                :value="user.role"
                @change="updateUserRole(user.id, $event.target.value)"
                class="role-select"
              >
                <option value="team-fan">Team Fan</option>
                <option value="team-player">Team Player</option>
                <option value="team-manager">Team Manager</option>
                <option value="admin">Admin</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      <!-- Edit User Modal -->
      <div v-if="showEditModal" class="modal-overlay" @click="closeEditModal">
        <div class="modal-content" @click.stop>
          <div class="modal-header">
            <h3>Edit User</h3>
            <button @click="closeEditModal" class="close-btn">×</button>
          </div>

          <div class="modal-body">
            <div class="form-group">
              <label>Display Name</label>
              <input
                v-model="editForm.display_name"
                type="text"
                class="form-input"
                placeholder="Display Name"
              />
            </div>

            <div class="form-group">
              <label>Username</label>
              <input
                v-model="editForm.username"
                type="text"
                class="form-input"
                placeholder="username (3-50 chars, letters, numbers, underscores)"
                @input="validateUsername"
              />
              <p v-if="usernameError" class="error-message">
                {{ usernameError }}
              </p>
              <p v-else-if="editForm.username" class="help-text">
                Login with: {{ editForm.username }}
              </p>
            </div>

            <div class="form-group">
              <label>Email (for notifications)</label>
              <input
                v-model="editForm.email"
                type="email"
                class="form-input"
                placeholder="email@example.com"
                @input="validateEmail"
              />
              <p v-if="emailError" class="error-message">{{ emailError }}</p>
            </div>

            <div v-if="updateError" class="error-message">
              {{ updateError }}
            </div>
          </div>

          <div class="modal-footer">
            <button @click="closeEditModal" class="btn-secondary">
              Cancel
            </button>
            <button
              @click="saveUserProfile"
              class="btn-primary"
              :disabled="saving || !!usernameError || !!emailError"
            >
              {{ saving ? 'Saving...' : 'Save Changes' }}
            </button>
          </div>
        </div>
      </div>

      <!-- Quick Stats -->
      <div class="quick-stats">
        <h3>Quick Statistics</h3>
        <div class="stats-grid">
          <div class="stat-item">
            <div class="stat-number">{{ users.length }}</div>
            <div class="stat-label">Total Users</div>
          </div>
          <div class="stat-item">
            <div class="stat-number">{{ adminCount }}</div>
            <div class="stat-label">Administrators</div>
          </div>
          <div class="stat-item">
            <div class="stat-number">{{ managerCount }}</div>
            <div class="stat-label">Team Managers</div>
          </div>
          <div class="stat-item">
            <div class="stat-number">{{ playerCount }}</div>
            <div class="stat-label">Players</div>
          </div>
        </div>
      </div>
    </template>
  </BaseProfile>
</template>

<script>
import { ref, computed, onMounted } from 'vue';
import { useAuthStore } from '@/stores/auth';
import BaseProfile from './BaseProfile.vue';
import { getApiBaseUrl } from '../../config/api';

export default {
  name: 'AdminProfile',
  components: {
    BaseProfile,
  },
  emits: ['logout'],
  setup() {
    const authStore = useAuthStore();
    const showUserManagement = ref(false);
    const loadingUsers = ref(false);
    const users = ref([]);

    // Edit modal state
    const showEditModal = ref(false);
    const editingUser = ref(null);
    const editForm = ref({
      display_name: '',
      username: '',
      email: '',
    });
    const usernameError = ref('');
    const emailError = ref('');
    const updateError = ref('');
    const saving = ref(false);

    const adminCount = computed(
      () => users.value.filter(u => u.role === 'admin').length
    );
    const managerCount = computed(
      () => users.value.filter(u => u.role === 'team-manager').length
    );
    const playerCount = computed(
      () => users.value.filter(u => u.role === 'team-player').length
    );

    const fetchUsers = async () => {
      if (!authStore.isAdmin) return;

      try {
        loadingUsers.value = true;
        const response = await authStore.apiRequest(
          `${getApiBaseUrl()}/api/auth/users`
        );
        users.value = response;
      } catch (error) {
        console.error('Error fetching users:', error);
        if (!error.message.includes('403')) {
          authStore.setError('Failed to load users');
        }
      } finally {
        loadingUsers.value = false;
      }
    };

    const updateUserRole = async (userId, newRole) => {
      try {
        await authStore.apiRequest(`${getApiBaseUrl()}/api/auth/users/role`, {
          method: 'PUT',
          body: JSON.stringify({
            user_id: userId,
            role: newRole,
          }),
        });
        await fetchUsers();
      } catch (error) {
        console.error('Error updating user role:', error);
        authStore.setError('Failed to update user role');
      }
    };

    const formatRole = role => {
      const roleMap = {
        admin: 'Administrator',
        'team-manager': 'Team Manager',
        'team-player': 'Team Player',
        'team-fan': 'Team Fan',
      };
      return roleMap[role] || role;
    };

    const getRoleClass = role => {
      return `role-${role?.replace('team-', '') || 'fan'}`;
    };

    const getInitials = name => {
      if (!name) return '?';
      return name
        .split(' ')
        .map(n => n[0])
        .join('')
        .toUpperCase()
        .slice(0, 2);
    };

    const formatDate = dateString => {
      if (!dateString) return '';
      const date = new Date(dateString);
      return date.toLocaleDateString('en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      });
    };

    const openEditModal = user => {
      editingUser.value = user;
      editForm.value = {
        display_name: user.display_name || '',
        username: user.username || '',
        email: user.email || '',
      };
      usernameError.value = '';
      emailError.value = '';
      updateError.value = '';
      showEditModal.value = true;
    };

    const closeEditModal = () => {
      showEditModal.value = false;
      editingUser.value = null;
      editForm.value = {
        display_name: '',
        username: '',
        email: '',
      };
      usernameError.value = '';
      emailError.value = '';
      updateError.value = '';
    };

    const validateUsername = () => {
      const username = editForm.value.username.trim();
      if (!username) {
        usernameError.value = '';
        return;
      }

      const usernameRegex = /^[a-zA-Z0-9_]{3,50}$/;
      if (!usernameRegex.test(username)) {
        usernameError.value =
          'Username must be 3-50 characters (letters, numbers, underscores only)';
        return;
      }

      usernameError.value = '';
    };

    const validateEmail = () => {
      const email = editForm.value.email.trim();
      if (!email) {
        emailError.value = '';
        return;
      }

      const emailRegex = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
      if (!emailRegex.test(email)) {
        emailError.value = 'Invalid email format';
        return;
      }

      emailError.value = '';
    };

    const saveUserProfile = async () => {
      if (!editingUser.value) return;

      try {
        saving.value = true;
        updateError.value = '';

        const updateData = {
          user_id: editingUser.value.id,
        };

        // Only include fields that were actually changed
        if (editForm.value.display_name !== editingUser.value.display_name) {
          updateData.display_name = editForm.value.display_name;
        }
        if (editForm.value.username !== (editingUser.value.username || '')) {
          updateData.username = editForm.value.username;
        }
        if (editForm.value.email !== (editingUser.value.email || '')) {
          updateData.email = editForm.value.email;
        }

        await authStore.apiRequest(
          `${getApiBaseUrl()}/api/auth/users/profile`,
          {
            method: 'PUT',
            body: JSON.stringify(updateData),
          }
        );

        // Refresh users list
        await fetchUsers();

        // Close modal
        closeEditModal();
      } catch (error) {
        console.error('Error updating user profile:', error);
        updateError.value = error.message || 'Failed to update user profile';
      } finally {
        saving.value = false;
      }
    };

    const navigateToAdmin = () => {
      // This would typically use vue-router
      // For now, just emit an event or use direct navigation
      console.log('Navigate to admin panel');
    };

    onMounted(async () => {
      if (authStore.isAdmin) {
        await fetchUsers();
      }
    });

    return {
      showUserManagement,
      loadingUsers,
      users,
      adminCount,
      managerCount,
      playerCount,
      fetchUsers,
      updateUserRole,
      formatRole,
      getRoleClass,
      getInitials,
      formatDate,
      navigateToAdmin,
      // Edit modal
      showEditModal,
      editForm,
      usernameError,
      emailError,
      updateError,
      saving,
      openEditModal,
      closeEditModal,
      validateUsername,
      validateEmail,
      saveUserProfile,
    };
  },
};
</script>

<style scoped>
.admin-section {
  background-color: rgb(var(--color-surface-alt));
  padding: 20px;
  border-radius: 8px;
  margin-bottom: 20px;
}

.admin-section h3 {
  color: #1e40af;
  margin-bottom: 20px;
  font-size: 18px;
}

:global(.dark .admin-section h3) {
  color: #779edb;
}

.admin-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 15px;
}

.admin-card {
  background: rgb(var(--color-card));
  padding: 20px;
  border-radius: 8px;
  border: 1px solid rgb(var(--color-line));
  cursor: pointer;
  transition: all 0.2s ease;
  text-align: center;
}

.admin-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
  border-color: #3b82f6;
}

.card-icon {
  font-size: 24px;
  margin-bottom: 10px;
}

.admin-card h4 {
  color: rgb(var(--color-fg));
  margin: 10px 0 5px 0;
  font-size: 16px;
}

.admin-card p {
  color: rgb(var(--color-fg-muted));
  font-size: 14px;
  margin: 0;
}

.user-management-section {
  background-color: rgb(var(--color-card));
  border: 1px solid rgb(var(--color-line));
  border-radius: 8px;
  margin-bottom: 20px;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px;
  border-bottom: 1px solid rgb(var(--color-line));
}

.close-btn {
  background: none;
  border: none;
  font-size: 24px;
  color: rgb(var(--color-fg-muted));
  cursor: pointer;
  padding: 0;
  width: 30px;
  height: 30px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.close-btn:hover {
  color: #dc2626;
}

.users-grid {
  display: grid;
  gap: 15px;
  padding: 20px;
}

.user-card {
  display: flex;
  align-items: center;
  padding: 15px;
  background-color: rgb(var(--color-surface-alt));
  border-radius: 8px;
  border: 1px solid rgb(var(--color-line));
}

.user-avatar {
  width: 50px;
  height: 50px;
  background-color: #3b82f6;
  color: white;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: bold;
  margin-right: 15px;
}

.user-details {
  flex: 1;
}

.user-details h4 {
  margin: 0 0 8px 0;
  color: rgb(var(--color-fg));
  font-size: 16px;
  font-weight: 600;
}

.user-info {
  margin-bottom: 8px;
}

.user-info p {
  margin: 3px 0;
}

.info-label {
  font-weight: 600;
  color: rgb(var(--color-fg-muted));
  font-size: 12px;
}

.user-username {
  color: #3b82f6;
  font-size: 14px;
  font-weight: 500;
}

.user-email {
  color: rgb(var(--color-fg-muted));
  font-size: 13px;
}

.user-team {
  color: #059669;
  font-size: 12px;
  margin-top: 5px;
}

.user-created {
  color: rgb(var(--color-fg-muted));
  font-size: 11px;
  margin-top: 5px;
}

.role-badge {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 12px;
  font-size: 12px;
  font-weight: 600;
  margin: 5px 0;
}

.role-select {
  padding: 6px 12px;
  border: 1px solid rgb(var(--color-line));
  border-radius: 4px;
  font-size: 14px;
  min-width: 140px;
  background-color: rgb(var(--color-card));
  color: rgb(var(--color-fg));
}

.quick-stats {
  background-color: rgb(var(--color-surface-alt));
  padding: 20px;
  border-radius: 8px;
  border: 1px solid rgb(var(--color-line));
}

.quick-stats h3 {
  color: rgb(var(--color-fg));
  margin-bottom: 15px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 15px;
}

.stat-item {
  text-align: center;
  background: rgb(var(--color-card));
  border: 1px solid rgb(var(--color-line));
  padding: 15px;
  border-radius: 6px;
}

.stat-number {
  font-size: 24px;
  font-weight: bold;
  color: #1e40af;
  margin-bottom: 5px;
}

:global(.dark .stat-number) {
  color: #779edb;
}

.stat-label {
  color: rgb(var(--color-fg-muted));
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

/* Slotted #profile-fields content gets this component's scope, so BaseProfile's
   .info-group layout doesn't apply — restore label/value spacing here. */
.info-group {
  display: flex;
  align-items: center;
  margin-bottom: 15px;
}

.info-group label {
  font-weight: 600;
  color: rgb(var(--color-fg));
  min-width: 120px;
  margin-right: 10px;
}

.admin-level {
  color: #dc2626;
  font-weight: 600;
}

:global(.dark .admin-level) {
  color: #f87171;
}

.permissions {
  color: #059669;
  font-weight: 600;
}

:global(.dark .permissions) {
  color: #34d399;
}

.role-admin {
  background-color: #fee2e2;
  color: #dc2626;
}
.role-manager {
  background-color: #dbeafe;
  color: #2563eb;
}
.role-player {
  background-color: #d1fae5;
  color: #059669;
}
.role-fan {
  background-color: #e5e7eb;
  color: #6b7280;
}

/* Edit user modal */
.user-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}

.edit-btn {
  padding: 6px 12px;
  background-color: rgb(var(--color-surface-alt));
  border: 1px solid rgb(var(--color-line));
  border-radius: 4px;
  cursor: pointer;
  font-size: 16px;
  transition: all 0.2s;
}

.edit-btn:hover {
  background-color: rgb(var(--color-line));
  border-color: rgb(var(--color-fg-muted));
}

.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-overlay);
}

.modal-content {
  background: rgb(var(--color-card));
  border-radius: 8px;
  max-width: 500px;
  width: 90%;
  max-height: 90vh;
  overflow-y: auto;
  box-shadow:
    0 20px 25px -5px rgba(0, 0, 0, 0.1),
    0 10px 10px -5px rgba(0, 0, 0, 0.04);
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 20px;
  border-bottom: 1px solid rgb(var(--color-line));
}

.modal-header h3 {
  margin: 0;
  color: rgb(var(--color-fg));
  font-size: 18px;
}

.modal-body {
  padding: 20px;
}

.form-group {
  margin-bottom: 20px;
}

.form-group label {
  display: block;
  margin-bottom: 8px;
  font-weight: 600;
  color: rgb(var(--color-fg));
  font-size: 14px;
}

.form-input {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid rgb(var(--color-line));
  border-radius: 4px;
  font-size: 14px;
  box-sizing: border-box;
  background-color: rgb(var(--color-card));
  color: rgb(var(--color-fg));
}

.form-input:focus {
  outline: none;
  border-color: #3b82f6;
  ring: 2px;
  ring-color: #93c5fd;
}

.help-text {
  margin-top: 4px;
  font-size: 12px;
  color: rgb(var(--color-fg-muted));
}

.error-message {
  margin-top: 4px;
  font-size: 12px;
  color: #dc2626;
  font-weight: 500;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  padding: 20px;
  border-top: 1px solid rgb(var(--color-line));
}

.btn-secondary {
  padding: 8px 16px;
  background-color: rgb(var(--color-card));
  border: 1px solid rgb(var(--color-line));
  border-radius: 4px;
  font-size: 14px;
  font-weight: 500;
  color: rgb(var(--color-fg));
  cursor: pointer;
  transition: all 0.2s;
}

.btn-secondary:hover {
  background-color: rgb(var(--color-surface-alt));
  border-color: rgb(var(--color-fg-muted));
}

.btn-primary {
  padding: 8px 16px;
  background-color: #3b82f6;
  border: 1px solid #3b82f6;
  border-radius: 4px;
  font-size: 14px;
  font-weight: 500;
  color: white;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-primary:hover:not(:disabled) {
  background-color: #2563eb;
  border-color: #2563eb;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.loading {
  text-align: center;
  padding: 20px;
  color: rgb(var(--color-fg-muted));
}
</style>
