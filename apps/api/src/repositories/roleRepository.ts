import { prisma } from '@/config/database';
import { Role, Prisma } from '@prisma/client';

export const roleRepository = {
  async create(data: Prisma.RoleCreateInput): Promise<Role> {
    return await prisma.role.create({
      data,
    });
  },

  async findById(id: string): Promise<Role | null> {
    return await prisma.role.findFirst({
      where: {
        id,
        deletedAt: null,
      },
    });
  },

  async findBySlug(slug: string, organizationId?: string): Promise<Role | null> {
    return await prisma.role.findFirst({
      where: {
        slug,
        isActive: true,
        organizationId: organizationId || null,
        deletedAt: null,
      },
    });
  },

  async findSystemRoles(): Promise<Role[]> {
    return await prisma.role.findMany({
      where: {
        isSystem: true,
        deletedAt: null,
      },
    });
  },

  async findOrganizationRoles(organizationId: string): Promise<Role[]> {
    return await prisma.role.findMany({
      where: {
        OR: [{ organizationId }, { isSystem: true }],
        deletedAt: null,
      },
      include: {
        permissions: {
          include: {
            permission: true,
          },
        },
      },
    });
  },

  async getUserRole(userId: string, organizationId: string): Promise<Role | null> {
    const userOrg = await prisma.userOrganization.findFirst({
      where: {
        userId,
        organizationId,
        isActive: true,
        deletedAt: null,
        role: { isActive: true, deletedAt: null, OR: [{ organizationId }, { organizationId: null, isSystem: true }] },
      },
      include: {
        role: true,
      },
    });

    return userOrg?.role || null;
  },

  async update(id: string, data: Prisma.RoleUpdateInput): Promise<Role> {
    return await prisma.role.update({
      where: { id },
      data,
    });
  },

  async softDelete(id: string): Promise<Role> {
    return await prisma.role.update({
      where: { id },
      data: {
        deletedAt: new Date(),
        isActive: false,
      },
    });
  },
};
