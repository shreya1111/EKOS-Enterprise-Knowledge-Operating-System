import { WorkflowExecution, TriggerType } from '@prisma/client';
import { workflowExecutionRepository } from '@/repositories/workflowExecutionRepository';
import { workflowRepository } from '@/repositories/workflowRepository';
import { WorkflowEngine } from '@/workflow/engine/workflowEngine';
import { WorkflowDefinition, ExecutionContext } from '@/types/workflow';
import { auditService } from '@/audit/auditService';
import { enqueueWorkflowExecution } from '@/jobs/queues/workflowQueue';
import { logger } from '@/utils/logger';
import { NotFoundError, ValidationError } from '@/utils/errors';

interface StartExecutionInput {
  workflowId: string;
  organizationId: string;
  triggerType: TriggerType;
  triggerPayload: Record<string, unknown>;
  triggeredById?: string;
  accessToken?: string;
  priority?: number;
}

export const workflowExecutionService = {
  /**
   * Enqueue a workflow run onto the BullMQ `workflow-execution` queue.
   * All executions (manual, scheduled, webhook, event-triggered) go through
   * this single path so retries/backoff/concurrency/priority/dead-letter
   * handling apply uniformly (see jobs/workers/workflowWorker.ts for the
   * actual execution, and jobs/queues/workflowQueue.ts for queue config).
   *
   * Only validates that the workflow exists and is published up front (fast
   * fail before enqueueing); the WorkflowExecution row itself is created by
   * the worker once the job is actually processed, so a queue backlog does
   * not pre-create "PENDING" rows for work that hasn't started yet.
   */
  async start(input: StartExecutionInput): Promise<{ jobId: string }> {
    const workflow = await workflowRepository.findById(input.workflowId);
    if (!workflow) throw new NotFoundError('Workflow not found');
    if (workflow.status !== 'PUBLISHED') {
      throw new ValidationError('Only published workflows can be executed');
    }

    const job = await enqueueWorkflowExecution(
      {
        workflowId: input.workflowId,
        organizationId: input.organizationId,
        triggerType: input.triggerType,
        triggerPayload: input.triggerPayload,
        triggeredById: input.triggeredById,
        accessToken: input.accessToken,
      },
      { priority: input.priority }
    );

    await auditService.workflowExecuted(input.organizationId, workflow.id, job.id ?? 'unknown', input.triggeredById);

    return { jobId: job.id ?? '' };
  },

  async execute(
    executionId: string,
    definition: WorkflowDefinition,
    input: Pick<StartExecutionInput, 'organizationId' | 'triggerPayload' | 'triggeredById' | 'accessToken'>
  ): Promise<void> {
    await workflowExecutionRepository.markRunning(executionId);

    const context: ExecutionContext = {
      organizationId: input.organizationId,
      executionId,
      triggerPayload: input.triggerPayload,
      nodeOutputs: {},
      accessToken: input.accessToken,
      triggeredById: input.triggeredById,
    };

    try {
      const engine = new WorkflowEngine(definition, context);
      const { completed, anyPaused } = await engine.run();

      if (anyPaused) {
        // Leave status RUNNING; will be finalized by resumeExecution() once
        // all pending approvals for this execution resolve.
        return;
      }

      const steps = await workflowExecutionRepository.findSteps(executionId);
      const anyFailed = steps.some((s) => s.status === 'FAILED');

      if (anyFailed) {
        const firstError = steps.find((s) => s.status === 'FAILED')?.error ?? 'One or more steps failed';
        await workflowExecutionRepository.markFailed(executionId, firstError);
        const execution = await workflowExecutionRepository.findById(executionId);
        if (execution) {
          await auditService.workflowFailed(input.organizationId, execution.workflowId, executionId, firstError);
        }
      } else if (completed) {
        await workflowExecutionRepository.markCompleted(executionId, context.nodeOutputs);
      }
    } catch (error) {
      const message = (error as Error).message;
      await workflowExecutionRepository.markFailed(executionId, message);
      const execution = await workflowExecutionRepository.findById(executionId);
      if (execution) {
        await auditService.workflowFailed(input.organizationId, execution.workflowId, executionId, message);
      }
    }
  },

  /**
   * Resume an execution after an approval node's ApprovalRequest resolves.
   * Called by approvalService/the approval decision route once a request
   * tied to `executionId` reaches a terminal status (APPROVED/REJECTED/
   * EXPIRED). Walks forward from the approval node's outgoing edges,
   * choosing the 'approved'/'rejected' sourceHandle.
   */
  async resumeAfterApproval(
    executionId: string,
    approvalNodeId: string,
    decision: 'APPROVED' | 'REJECTED' | 'EXPIRED'
  ): Promise<void> {
    const execution = await workflowExecutionRepository.findById(executionId);
    if (!execution) return;

    const version = await workflowRepository.findVersionById(execution.workflowVersionId);
    const definition = version ? (version.definition as unknown as WorkflowDefinition) : undefined;

    if (!definition) {
      logger.error('Cannot resume execution: workflow version definition not found', { executionId });
      return;
    }

    const handle = decision === 'APPROVED' ? 'approved' : 'rejected';
    const matchingEdges = definition.edges.filter((e) => e.source === approvalNodeId && (e.sourceHandle ?? 'approved') === handle);

    const context: ExecutionContext = {
      organizationId: execution.organizationId,
      executionId,
      triggerPayload: execution.input as Record<string, unknown>,
      nodeOutputs: (execution.output as Record<string, unknown>) ?? {},
    };

    const engine = new WorkflowEngine(definition, context);

    try {
      // `resumeFrom` walks all outgoing edges of approvalNodeId, but we only
      // want to follow the edge(s) matching this decision's handle
      // (approved/rejected) -- so resume specifically from each matching
      // edge's target, not from the approval node itself (which would also
      // re-walk the other, non-matching handle's edges).
      const branchResults = await Promise.all(matchingEdges.map((edge) => engine.resumeFromNode(edge.target)));
      const anyPaused = branchResults.some((r) => r.paused);

      if (anyPaused) {
        // Another approval further down this branch is now pending; leave RUNNING.
        return;
      }

      const steps = await workflowExecutionRepository.findSteps(executionId);
      const anyFailed = steps.some((s) => s.status === 'FAILED');

      if (anyFailed) {
        await workflowExecutionRepository.markFailed(executionId, 'One or more post-approval steps failed');
      } else {
        await workflowExecutionRepository.markCompleted(executionId, context.nodeOutputs);
      }
    } catch (error) {
      await workflowExecutionRepository.markFailed(executionId, (error as Error).message);
    }
  },

  async cancel(executionId: string): Promise<WorkflowExecution> {
    return await workflowExecutionRepository.markCancelled(executionId);
  },

  async getByIdWithSteps(executionId: string) {
    const execution = await workflowExecutionRepository.findByIdWithSteps(executionId);
    if (!execution) throw new NotFoundError('Execution not found');
    return execution;
  },

  async list(organizationId: string, options: { workflowId?: string; status?: never; page: number; pageSize: number }) {
    return await workflowExecutionRepository.findByOrganization(organizationId, options as never);
  },
};
