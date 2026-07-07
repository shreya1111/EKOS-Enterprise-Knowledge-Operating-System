import { prisma } from '@/config/database';
import { AuditLog, Prisma } from '@prisma/client';

export const auditLogRepository = {
  async create(data: Prisma.AuditLogCreateInput): Promise<AuditLog> {
    return await prisma.auditLog.create({
      data,
    });
  },

  async findByUserId(userId: string, limit: number = 100): Promise<AuditLog[]> {
    return await prisma.auditLog.findMany({
      where: {
        userId,
      },
      orderBy: {
        createdAt: 'desc',
      },
      take: limit,
    });
  },

  async findByOrganizationId(organizationId: string, limit: number = 100): Promise<AuditLog[]> {
    return await prisma.auditLog.findMany({
      where: {
        organizationId,
      },
      orderBy: {
        createdAt: 'desc',
      },
      take: limit,
    });
  },

  async findByResource(resource: string, resourceId: string): Promise<AuditLog[]> {
    return await prisma.auditLog.findMany({
      where: {
        resource,
        resourceId,
      },
      orderBy: {
        createdAt: 'desc',
      },
    });
  },
};
