import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { analyticsService } from '@/analytics/analyticsService';
import { ForbiddenError } from '@/utils/errors';

function requireOrganizationId(req: AuthRequest): string {
  const organizationId = req.user?.organizationId;
  if (!organizationId) throw new ForbiddenError('Organization required');
  return organizationId;
}

type Range = '24h' | '7d' | '30d' | '90d';

export const analyticsController = {
  /** GET /analytics -- combined summary across every metric family, for the main Analytics Dashboard. */
  async getSummary(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const range = req.query.range as Range | undefined;

      const [workflow, tasks, approvals, notifications, aiUsage, documents] = await Promise.all([
        analyticsService.workflowExecutionStats(organizationId, range),
        analyticsService.taskCompletionStats(organizationId, range),
        analyticsService.approvalStats(organizationId, range),
        analyticsService.notificationStats(organizationId, range),
        analyticsService.aiUsageStats(organizationId, range),
        analyticsService.documentProcessingStats(organizationId),
      ]);

      res.json({
        success: true,
        data: { range: range ?? 'all', workflow, tasks, approvals, notifications, aiUsage, documents },
      });
    } catch (error) {
      next(error);
    }
  },

  async getWorkflowStats(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const stats = await analyticsService.workflowExecutionStats(organizationId, req.query.range as Range);
      res.json({ success: true, data: stats });
    } catch (error) {
      next(error);
    }
  },

  async getTaskStats(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const stats = await analyticsService.taskCompletionStats(organizationId, req.query.range as Range);
      res.json({ success: true, data: stats });
    } catch (error) {
      next(error);
    }
  },

  async getApprovalStats(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const stats = await analyticsService.approvalStats(organizationId, req.query.range as Range);
      res.json({ success: true, data: stats });
    } catch (error) {
      next(error);
    }
  },

  async getAiUsageStats(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const stats = await analyticsService.aiUsageStats(organizationId, req.query.range as Range);
      res.json({ success: true, data: stats });
    } catch (error) {
      next(error);
    }
  },

  async getUserActivityStats(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const stats = await analyticsService.userActivityStats(organizationId, req.query.range as Range);
      res.json({ success: true, data: stats });
    } catch (error) {
      next(error);
    }
  },

  async getOrganizationActivityStats(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const stats = await analyticsService.organizationActivityStats(organizationId, req.query.range as Range);
      res.json({ success: true, data: stats });
    } catch (error) {
      next(error);
    }
  },
};
