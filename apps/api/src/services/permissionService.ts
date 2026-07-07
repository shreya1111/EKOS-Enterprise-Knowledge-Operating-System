import { permissionRepository } from '@/repositories/permissionRepository';
import { Permission } from '@prisma/client';

export const permissionService = {
  async findAll(): Promise<Permission[]> {
    return await permissionRepository.findAll();
  },

  async getUserPermissions(userId: string, organizationId: string): Promise<Permission[]> {
    return await permissionRepository.getUserPermissions(userId, organizationId);
  },
};
