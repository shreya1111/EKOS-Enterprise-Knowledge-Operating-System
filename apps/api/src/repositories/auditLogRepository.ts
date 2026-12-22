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

  // ---------------------------------------------------------------------
  // Phase 5: Analytics aggregations (User Activity / Organization Activity)
  // ---------------------------------------------------------------------

  async activityByUser(
    organizationId: string,
    since?: Date
  ): Promise<Array<{ userId: string | null; count: number }>> {
    const results = await prisma.auditLog.groupBy({
      by: ['userId'],
      where: { organizationId, ...(since ? { createdAt: { gte: since } } : {}) },
      _count: { id: true },
      orderBy: { _count: { id: 'desc' } },
    });
    return results.map((r) => ({ userId: r.userId, count: r._count.id }));
  },

  async activityByResource(
    organizationId: string,
    since?: Date
  ): Promise<Array<{ resource: string; action: string; count: number }>> {
    const results = await prisma.auditLog.groupBy({
      by: ['resource', 'action'],
      where: { organizationId, ...(since ? { createdAt: { gte: since } } : {}) },
      _count: { id: true },
    });
    return results.map((r) => ({ resource: r.resource, action: r.action, count: r._count.id }));
  },
};
