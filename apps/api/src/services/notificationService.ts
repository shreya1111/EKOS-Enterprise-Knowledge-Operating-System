import { Notification, NotificationChannel } from '@prisma/client';
import { notificationRepository } from '@/repositories/notificationRepository';
import { notificationDispatcher } from '@/notifications/notificationDispatcher';
import { renderTemplate } from '@/notifications/templateEngine';
import { workflowConfig } from '@/config/workflowConfig';
import { logger } from '@/utils/logger';
import { NotFoundError } from '@/utils/errors';

interface SendNotificationInput {
  organizationId: string;
  userId?: string;
  channel: NotificationChannel;
  to: string; // resolved destination: email address, webhook URL, phone number
  templateId?: string;
  subject?: string;
  body?: string;
  variables?: Record<string, unknown>;
  scheduledFor?: Date;
}

export const notificationService = {
  /**
   * Create a Notification row. If `scheduledFor` is in the future, the row
   * is left PENDING and picked up later by the retry/dispatch job; otherwise
   * it is sent immediately.
   */
  async send(input: SendNotificationInput): Promise<Notification> {
    let subject = input.subject;
    let body = input.body ?? '';

    if (input.templateId) {
      const template = await notificationRepository.findTemplateById(input.templateId);
      if (!template) {
        throw new NotFoundError('Notification template not found');
      }
      subject = template.subject ? renderTemplate(template.subject, input.variables ?? {}) : subject;
      body = renderTemplate(template.body, input.variables ?? {});
    }

    const notification = await notificationRepository.create({
      organization: { connect: { id: input.organizationId } },
      ...(input.userId ? { user: { connect: { id: input.userId } } } : {}),
      ...(input.templateId ? { template: { connect: { id: input.templateId } } } : {}),
      channel: input.channel,
      subject,
      body,
      metadata: { to: input.to, ...(input.variables ?? {}) },
      scheduledFor: input.scheduledFor,
    });

    const isDue = !input.scheduledFor || input.scheduledFor <= new Date();
    if (isDue) {
      await this.dispatch(notification.id);
    }

    return notification;
  },

  /** Attempt delivery of a single notification, updating its status/retry count. */
  async dispatch(notificationId: string): Promise<void> {
    const notification = await notificationRepository.findById(notificationId);
    if (!notification) return;

    const to = (notification.metadata as Record<string, unknown> | null)?.to as string | undefined;
    if (!to) {
      await notificationRepository.markFailed(notificationId, 'Notification has no destination (metadata.to)');
      return;
    }

    try {
      const handler = notificationDispatcher.getHandler(notification.channel);
      await handler.send({ to, subject: notification.subject ?? undefined, body: notification.body });
      await notificationRepository.markSent(notificationId);
    } catch (error) {
      const message = (error as Error).message;
      logger.error('Notification dispatch failed', { notificationId, channel: notification.channel, error: message });

      if (notification.retryCount + 1 >= workflowConfig.notifications.maxRetries) {
        await notificationRepository.markFailed(notificationId, message);
      } else {
        await notificationRepository.incrementRetry(notificationId);
      }
    }
  },

  /** Retry all PENDING/RETRYING notifications that are due. Called by the notification retry job. */
  async processRetries(): Promise<number> {
    const pending = await notificationRepository.findPendingRetryable(workflowConfig.notifications.maxRetries);
    for (const notification of pending) {
      await this.dispatch(notification.id);
    }
    return pending.length;
  },

  async listForUser(userId: string, organizationId: string, page: number, pageSize: number) {
    return await notificationRepository.findByUser(userId, organizationId, { page, pageSize });
  },

  async markRead(notificationId: string): Promise<Notification> {
    return await notificationRepository.markSent(notificationId);
  },

  async createTemplate(input: {
    organizationId: string;
    name: string;
    channel: NotificationChannel;
    subject?: string;
    body: string;
  }) {
    return await notificationRepository.createTemplate({
      organization: { connect: { id: input.organizationId } },
      name: input.name,
      channel: input.channel,
      subject: input.subject,
      body: input.body,
    });
  },

  async listTemplates(organizationId: string) {
    return await notificationRepository.findTemplatesByOrganization(organizationId);
  },
};
