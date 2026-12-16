import { prisma } from '@/config/database';
import { Organization, UserOrganization, Prisma } from '@prisma/client';

export const organizationRepository = {
  async create(data: Prisma.OrganizationCreateInput): Promise<Organization> {
    return await prisma.organization.create({
      data,
    });
  },

  async findById(id: string): Promise<Organization | null> {
    return await prisma.organization.findFirst({
      where: {
        id,
        deletedAt: null,
      },
    });
  },

  async findBySlug(slug: string): Promise<Organization | null> {
    return await prisma.organization.findFirst({
      where: {
        slug,
        deletedAt: null,
      },
    });
  },

  async update(id: string, data: Prisma.OrganizationUpdateInput): Promise<Organization> {
    return await prisma.organization.update({
      where: { id },
      data,
    });
  },

  async softDelete(id: string): Promise<Organization> {
    return await prisma.organization.update({
      where: { id },
      data: {
        deletedAt: new Date(),
        isActive: false,
      },
    });
  },

  async findUserOrganizations(userId: string): Promise<UserOrganization[]> {
    return await prisma.userOrganization.findMany({
      where: {
        userId,
        deletedAt: null,
        organization: {
          deletedAt: null,
        },
      },
      include: {
        organization: true,
        role: true,
      },
    });
  },

  async findUserOrganization(
    userId: string,
    organizationId: string
  ): Promise<UserOrganization | null> {
    return await prisma.userOrganization.findFirst({
      where: {
        userId,
        organizationId,
        organization: { isActive: true, deletedAt: null },
        deletedAt: null,
      },
      include: {
        role: true,
      },
    });
  },

  async addUserToOrganization(
    userId: string,
    organizationId: string,
    roleId: string
  ): Promise<UserOrganization> {
    return await prisma.userOrganization.upsert({
      where: { userId_organizationId: { userId, organizationId } },
      update: { deletedAt: null, isActive: true, roleId },
      create: {
        userId,
        organizationId,
        roleId,
      },
    });
  },

  async removeUserFromOrganization(userId: string, organizationId: string): Promise<void> {
    await prisma.userOrganization.updateMany({
      where: {
        userId,
        organizationId,
      },
      data: {
        deletedAt: new Date(),
        isActive: false,
      },
    });
  },
};
