import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { notificationService } from '@/services/notificationService';
import { ForbiddenError } from '@/utils/errors';

function requireOrganizationId(req: AuthRequest): string {
  const organizationId = req.user?.organizationId;
  if (!organizationId) throw new ForbiddenError('Organization required');
  return organizationId;
}

export const notificationController = {
  /** Notification Center: the current user's in-app notifications. */
  async getMine(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const page = parseInt((req.query.page as string) || '1', 10);
      const pageSize = parseInt((req.query.pageSize as string) || '20', 10);
      const unreadOnly = req.query.unreadOnly === 'true';

      const { notifications, total } = await notificationService.listForUser(
        req.user!.userId,
        organizationId,
        page,
        pageSize
      );

      res.json({ success: true, data: { notifications, total, page, pageSize, unreadOnly } });
    } catch (error) {
      next(error);
    }
  },

  async markRead(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const notification = await notificationService.markRead(id);
      res.json({ success: true, data: { notification } });
    } catch (error) {
      next(error);
    }
  },

  async send(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const { channel, to, userId, subject, body, templateId, variables } = req.body;

      const notification = await notificationService.send({
        organizationId,
        channel,
        to,
        userId,
        subject,
        body,
        templateId,
        variables,
      });

      res.status(201).json({ success: true, message: 'Notification queued', data: { notification } });
    } catch (error) {
      next(error);
    }
  },

  async createTemplate(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const { name, channel, subject, body } = req.body;

      const template = await notificationService.createTemplate({ organizationId, name, channel, subject, body });
      res.status(201).json({ success: true, message: 'Template created', data: { template } });
    } catch (error) {
      next(error);
    }
  },

  async listTemplates(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const templates = await notificationService.listTemplates(organizationId);
      res.json({ success: true, data: { templates } });
    } catch (error) {
      next(error);
    }
  },
};
