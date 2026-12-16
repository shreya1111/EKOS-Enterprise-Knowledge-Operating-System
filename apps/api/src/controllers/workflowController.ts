import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { workflowService } from '@/services/workflowService';
import { workflowExecutionService } from '@/services/workflowExecutionService';
import { ForbiddenError } from '@/utils/errors';
import { WorkflowStatus, TriggerType } from '@prisma/client';

function requireOrganizationId(req: AuthRequest): string {
  const organizationId = req.user?.organizationId;
  if (!organizationId) throw new ForbiddenError('Organization required');
  return organizationId;
}

export const workflowController = {
  async create(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const { name, description, category, tags, isTemplate, definition } = req.body;

      const workflow = await workflowService.create({
        organizationId,
        createdById: req.user!.userId,
        name,
        description,
        category,
        tags,
        isTemplate,
        definition,
      });

      res.status(201).json({ success: true, message: 'Workflow created successfully', data: { workflow } });
    } catch (error) {
      next(error);
    }
  },

  async getAll(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const page = parseInt((req.query.page as string) || '1', 10);
      const pageSize = parseInt((req.query.pageSize as string) || '20', 10);
      const status = req.query.status as WorkflowStatus | undefined;
      const isTemplate = req.query.isTemplate === 'true' ? true : req.query.isTemplate === 'false' ? false : undefined;

      const { workflows, total } = await workflowService.list(organizationId, { status, isTemplate, page, pageSize });

      res.json({ success: true, data: { workflows, total, page, pageSize } });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const workflow = await workflowService.getByIdWithVersions(id);
      res.json({ success: true, data: { workflow } });
    } catch (error) {
      next(error);
    }
  },

  async update(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const { id } = req.params;
      const workflow = await workflowService.update(id, req.user!.userId, organizationId, req.body);
      res.json({ success: true, message: 'Workflow updated successfully', data: { workflow } });
    } catch (error) {
      next(error);
    }
  },

  async delete(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      await workflowService.delete(id);
      res.json({ success: true, message: 'Workflow deleted successfully' });
    } catch (error) {
      next(error);
    }
  },

  async publish(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const { id } = req.params;
      const { version } = req.body;
      const workflow = await workflowService.publish(id, req.user!.userId, organizationId, version);
      res.json({ success: true, message: 'Workflow published successfully', data: { workflow } });
    } catch (error) {
      next(error);
    }
  },

  async rollback(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const { id } = req.params;
      const { version } = req.body;
      const workflow = await workflowService.rollback(id, req.user!.userId, organizationId, version);
      res.json({ success: true, message: 'Workflow rolled back successfully', data: { workflow } });
    } catch (error) {
      next(error);
    }
  },

  async listVersions(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const versions = await workflowService.listVersions(id);
      res.json({ success: true, data: { versions } });
    } catch (error) {
      next(error);
    }
  },

  async archive(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const workflow = await workflowService.archive(id);
      res.json({ success: true, message: 'Workflow archived successfully', data: { workflow } });
    } catch (error) {
      next(error);
    }
  },

  async execute(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const { id } = req.params;
      const { payload, priority } = req.body;
      const authHeader = req.headers.authorization;
      const accessToken = authHeader?.startsWith('Bearer ') ? authHeader.substring(7) : undefined;

      const result = await workflowExecutionService.start({
        workflowId: id,
        organizationId,
        triggerType: 'MANUAL' as TriggerType,
        triggerPayload: payload ?? {},
        triggeredById: req.user!.userId,
        accessToken,
        priority,
      });

      res.status(202).json({ success: true, message: 'Workflow execution queued', data: result });
    } catch (error) {
      next(error);
    }
  },

  async addTrigger(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const { type, config } = req.body;
      const trigger = await workflowService.addTrigger(id, type, config);
      res.status(201).json({ success: true, message: 'Trigger added successfully', data: { trigger } });
    } catch (error) {
      next(error);
    }
  },

  async listTriggers(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const triggers = await workflowService.listTriggers(id);
      res.json({ success: true, data: { triggers } });
    } catch (error) {
      next(error);
    }
  },

  async removeTrigger(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { triggerId } = req.params;
      await workflowService.removeTrigger(triggerId);
      res.json({ success: true, message: 'Trigger removed successfully' });
    } catch (error) {
      next(error);
    }
  },
};
