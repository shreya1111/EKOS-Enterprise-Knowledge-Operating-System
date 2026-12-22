import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { approvalService } from '@/workflow/approvals/approvalService';
import { ForbiddenError } from '@/utils/errors';
import { ApprovalStatus } from '@prisma/client';

function requireOrganizationId(req: AuthRequest): string {
  const organizationId = req.user?.organizationId;
  if (!organizationId) throw new ForbiddenError('Organization required');
  return organizationId;
}

export const approvalController = {
  async create(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const { title, description, type, approverIds, timeoutHours, escalateToId } = req.body;

      const request = await approvalService.create({
        organizationId,
        title,
        description,
        type,
        requestedById: req.user!.userId,
        approverIds,
        timeoutHours,
        escalateToId,
      });

      res.status(201).json({ success: true, message: 'Approval request created', data: { request } });
    } catch (error) {
      next(error);
    }
  },

  async getAll(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const page = parseInt((req.query.page as string) || '1', 10);
      const pageSize = parseInt((req.query.pageSize as string) || '20', 10);
      const status = req.query.status as ApprovalStatus | undefined;

      const { requests, total } = await approvalService.list(organizationId, { status, page, pageSize });
      res.json({ success: true, data: { requests, total, page, pageSize } });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const request = await approvalService.getByIdWithSteps(id);
      res.json({ success: true, data: { request } });
    } catch (error) {
      next(error);
    }
  },

  /** Approval Center inbox: pending steps assigned to the current user. */
  async getMyPending(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const steps = await approvalService.listPendingForApprover(req.user!.userId, organizationId);
      res.json({ success: true, data: { steps } });
    } catch (error) {
      next(error);
    }
  },

  async decide(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { stepId } = req.params;
      const { decision, comment } = req.body;
      const step = await approvalService.decide(stepId, req.user!.userId, decision, comment);
      res.json({ success: true, message: 'Approval decision recorded', data: { step } });
    } catch (error) {
      next(error);
    }
  },
};
