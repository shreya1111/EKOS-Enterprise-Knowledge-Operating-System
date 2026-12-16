import { Response, NextFunction } from 'express';
import { AuthRequest } from '@/middlewares/auth';
import { workflowExecutionService } from '@/services/workflowExecutionService';
import { workflowQueue } from '@/jobs/queues/workflowQueue';
import { ForbiddenError } from '@/utils/errors';
import { ExecutionStatus } from '@prisma/client';

function requireOrganizationId(req: AuthRequest): string {
  const organizationId = req.user?.organizationId;
  if (!organizationId) throw new ForbiddenError('Organization required');
  return organizationId;
}

export const executionController = {
  async getAll(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const organizationId = requireOrganizationId(req);
      const page = parseInt((req.query.page as string) || '1', 10);
      const pageSize = parseInt((req.query.pageSize as string) || '20', 10);
      const workflowId = req.query.workflowId as string | undefined;
      const status = req.query.status as ExecutionStatus | undefined;

      const { executions, total } = await workflowExecutionService.list(organizationId, {
        workflowId,
        status: status as never,
        page,
        pageSize,
      });

      res.json({ success: true, data: { executions, total, page, pageSize } });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const execution = await workflowExecutionService.getByIdWithSteps(id);
      res.json({ success: true, data: { execution } });
    } catch (error) {
      next(error);
    }
  },

  async cancel(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { id } = req.params;
      const execution = await workflowExecutionService.cancel(id);
      res.json({ success: true, message: 'Execution cancelled', data: { execution } });
    } catch (error) {
      next(error);
    }
  },

  /** Job Queue view: BullMQ queue depth/state counts, for the Job Queue monitor page. */
  async getQueueStats(_req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const counts = await workflowQueue.getJobCounts(
        'active',
        'waiting',
        'completed',
        'failed',
        'delayed',
        'paused'
      );
      res.json({ success: true, data: { queue: 'workflow-execution', counts } });
    } catch (error) {
      next(error);
    }
  },

  /** Dead Letter Queue view: failed jobs that exhausted their retry attempts. */
  async getFailedJobs(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const start = parseInt((req.query.start as string) || '0', 10);
      const end = parseInt((req.query.end as string) || '20', 10);
      const failedJobs = await workflowQueue.getFailed(start, end);

      res.json({
        success: true,
        data: {
          jobs: failedJobs.map((job) => ({
            id: job.id,
            data: job.data,
            failedReason: job.failedReason,
            attemptsMade: job.attemptsMade,
            timestamp: job.timestamp,
          })),
        },
      });
    } catch (error) {
      next(error);
    }
  },

  async retryFailedJob(req: AuthRequest, res: Response, next: NextFunction): Promise<void> {
    try {
      const { jobId } = req.params;
      const job = await workflowQueue.getJob(jobId);
      if (!job) {
        res.status(404).json({ success: false, message: 'Job not found' });
        return;
      }
      await job.retry();
      res.json({ success: true, message: 'Job requeued for retry' });
    } catch (error) {
      next(error);
    }
  },
};
