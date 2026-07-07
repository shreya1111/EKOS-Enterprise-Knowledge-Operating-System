// Export shared utilities and constants

export const ROLE_SLUGS = {
  OWNER: 'owner',
  ADMIN: 'admin',
  MANAGER: 'manager',
  EMPLOYEE: 'employee',
  VIEWER: 'viewer',
} as const;

export const PERMISSION_ACTIONS = {
  VIEW: 'view',
  CREATE: 'create',
  UPDATE: 'update',
  DELETE: 'delete',
  INVITE: 'invite',
  REMOVE: 'remove',
} as const;

export const PERMISSION_RESOURCES = {
  ORGANIZATION: 'organization',
  USER: 'user',
  TEAM: 'team',
  ROLE: 'role',
  PERMISSION: 'permission',
} as const;

// Helper functions
export function formatDate(date: Date | string): string {
  return new Date(date).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });
}

export function getInitials(firstName: string, lastName: string): string {
  return `${firstName.charAt(0)}${lastName.charAt(0)}`.toUpperCase();
}
