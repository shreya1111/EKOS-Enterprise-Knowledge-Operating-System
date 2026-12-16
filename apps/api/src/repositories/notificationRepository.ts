import { prisma } from '@/config/database';
import {
  Notification,
  NotificationTemplate,
  Prisma,
  NotificationStatus,
  NotificationChannel,
} from '@prisma/client';

export const notificationRepository = {
  async create(data: Prisma.NotificationCreateInput): Promise<Notification> {
    return await prisma.notification.create({ data });
  },

  async findById(id: string): Promise<Notification | null> {
    return await prisma.notification.findUnique({ where: { id } });
  },

  async findByUser(
    userId: string,
    organizationId: string,
    options: { page: number; pageSize: number; unreadOnly?: boolean }
  ): Promise<{ notifications: Notification[]; total: number }> {
    const where: Prisma.NotificationWhereInput = {
      userId,
      organizationId,
      channel: 'IN_APP',
      ...(options.unreadOnly ? { status: { not: 'SENT' } } : {}),
    };

    const [notifications, total] = await Promise.all([
      prisma.notification.findMany({
        where,
        orderBy: { createdAt: 'desc' },
        skip: (options.page - 1) * options.pageSize,
        take: options.pageSize,
      }),
      prisma.notification.count({ where }),
    ]);

    return { notifications, total };
  },

  async findPendingRetryable(maxRetries: number): Promise<Notification[]> {
    return await prisma.notification.findMany({
      where: {
        status: { in: ['PENDING', 'RETRYING'] },
        retryCount: { lt: maxRetries },
        OR: [{ scheduledFor: null }, { scheduledFor: { lte: new Date() } }],
      },
      take: 100,
    });
  },

  async update(id: string, data: Prisma.NotificationUpdateInput): Promise<Notification> {
    return await prisma.notification.update({ where: { id }, data });
  },

  async markSent(id: string): Promise<Notification> {
    return await prisma.notification.update({
      where: { id },
      data: { status: 'SENT', sentAt: new Date() },
    });
  },

  async markFailed(id: string, error: string): Promise<Notification> {
    return await prisma.notification.update({
      where: { id },
      data: { status: 'FAILED', error },
    });
  },

  async incrementRetry(id: string): Promise<Notification> {
    return await prisma.notification.update({
      where: { id },
      data: { retryCount: { increment: 1 }, status: 'RETRYING' },
    });
  },

  // Templates

  async createTemplate(data: Prisma.NotificationTemplateCreateInput): Promise<NotificationTemplate> {
    return await prisma.notificationTemplate.create({ data });
  },

  async findTemplateById(id: string): Promise<NotificationTemplate | null> {
    return await prisma.notificationTemplate.findFirst({ where: { id, deletedAt: null } });
  },

  async findTemplatesByOrganization(organizationId: string): Promise<NotificationTemplate[]> {
    return await prisma.notificationTemplate.findMany({
      where: { organizationId, deletedAt: null },
    });
  },

  async updateTemplate(id: string, data: Prisma.NotificationTemplateUpdateInput): Promise<NotificationTemplate> {
    return await prisma.notificationTemplate.update({ where: { id }, data });
  },

  async statsByChannel(organizationId: string, since?: Date): Promise<Record<string, number>> {
    const results = await prisma.notification.groupBy({
      by: ['channel', 'status'],
      where: { organizationId, ...(since ? { createdAt: { gte: since } } : {}) },
      _count: { id: true },
    });
    return results.reduce((acc, r) => {
      const key = `${r.channel}:${r.status}`;
      acc[key] = r._count.id;
      return acc;
    }, {} as Record<string, number>);
  },
};
