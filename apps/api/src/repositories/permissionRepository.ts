import { prisma } from '@/config/database';
import { Permission, Prisma } from '@prisma/client';

export const permissionRepository = {
  async create(data: Prisma.PermissionCreateInput): Promise<Permission> {
    return await prisma.permission.create({
      data,
    });
  },

  async findById(id: string): Promise<Permission | null> {
    return await prisma.permission.findFirst({
      where: {
        id,
        deletedAt: null,
      },
    });
  },

  async findBySlug(slug: string): Promise<Permission | null> {
    return await prisma.permission.findFirst({
      where: {
        slug,
        deletedAt: null,
      },
    });
  },

  async findAll(): Promise<Permission[]> {
    return await prisma.permission.findMany({
      where: {
        deletedAt: null,
      },
    });
  },

  async getUserPermissions(userId: string, organizationId: string): Promise<Permission[]> {
    const userOrg = await prisma.userOrganization.findFirst({
      where: {
        userId,
        organizationId,
        isActive: true,
        organization: { isActive: true, deletedAt: null },
        role: { isActive: true, deletedAt: null, OR: [{ organizationId }, { organizationId: null, isSystem: true }] },
        deletedAt: null,
      },
      include: {
        role: {
          include: {
            permissions: {
              where: { permission: { isActive: true, deletedAt: null } },
              include: {
                permission: true,
              },
            },
          },
        },
      },
    });

    return userOrg?.role.permissions.map((rp) => rp.permission) || [];
  },

  async assignPermissionToRole(roleId: string, permissionId: string): Promise<void> {
    await prisma.rolePermission.create({
      data: {
        roleId,
        permissionId,
      },
    });
  },

  async removePermissionFromRole(roleId: string, permissionId: string): Promise<void> {
    await prisma.rolePermission.deleteMany({
      where: {
        roleId,
        permissionId,
      },
    });
  },
};
