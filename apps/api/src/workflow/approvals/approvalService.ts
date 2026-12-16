import { ApprovalRequest, ApprovalStatus, ApprovalStep, ApprovalType } from '@prisma/client';
import { approvalRepository } from '@/repositories/approvalRepository';
import { auditService } from '@/audit/auditService';
import { notificationService } from '@/services/notificationService';
import { workflowConfig } from '@/config/workflowConfig';
import { NotFoundError, ForbiddenError, ValidationError } from '@/utils/errors';
import { logger } from '@/utils/logger';

interface CreateApprovalInput {
  organizationId: string;
  executionId?: string;
  title: string;
  description?: string;
  type: ApprovalType;
  requestedById: string;
  approverIds: string[]; // for PARALLEL/SINGLE: all get level 0. For SEQUENTIAL/MULTI_LEVEL: index == level.
  timeoutHours?: number;
  escalateToId?: string;
}

/**
 * Approval System: supports Single, Multi-Level, Parallel, and Sequential
 * approval, all modeled through `ApprovalStep.level`:
 *   - SINGLE:        one approver, level 0.
 *   - PARALLEL:      multiple approvers, all level 0 -- ANY or ALL must
 *                     approve depending on business rule (this implementation
 *                     requires ALL parallel approvers to approve, matching
 *                     typical enterprise "unanimous parallel approval" use).
 *   - SEQUENTIAL:    multiple approvers, incrementing levels (0,1,2,...) --
 *                     each level's approver can only decide once all lower
 *                     levels have approved.
 *   - MULTI_LEVEL:   same mechanics as SEQUENTIAL (kept as a distinct enum
 *                     value since it's called out separately in the product
 *                     requirements, but the underlying level-based algorithm
 *                     is identical).
 */
export const approvalService = {
  async create(input: CreateApprovalInput): Promise<ApprovalRequest> {
    if (input.approverIds.length === 0) {
      throw new ValidationError('An approval request requires at least one approver');
    }

    const timeoutHours = input.timeoutHours ?? workflowConfig.approvals.defaultTimeoutHours;
    const timeoutAt = new Date(Date.now() + timeoutHours * 60 * 60 * 1000);

    const request = await approvalRepository.create({
      organization: { connect: { id: input.organizationId } },
      ...(input.executionId ? { execution: { connect: { id: input.executionId } } } : {}),
      title: input.title,
      description: input.description,
      type: input.type,
      requestedBy: { connect: { id: input.requestedById } },
      timeoutAt,
      ...(input.escalateToId ? { escalatedTo: { connect: { id: input.escalateToId } } } : {}),
    });

    const isSequential = input.type === 'SEQUENTIAL' || input.type === 'MULTI_LEVEL';

    for (let i = 0; i < input.approverIds.length; i++) {
      await approvalRepository.createStep({
        approvalRequest: { connect: { id: request.id } },
        approver: { connect: { id: input.approverIds[i] } },
        level: isSequential ? i : 0,
      });
    }

    // Notify only the approver(s) eligible to act right now: level 0 for
    // sequential/multi-level, everyone for single/parallel.
    const eligibleApproverIds = isSequential ? [input.approverIds[0]] : input.approverIds;
    for (const approverId of eligibleApproverIds) {
      await notificationService.send({
        organizationId: input.organizationId,
        userId: approverId,
        channel: 'IN_APP',
        to: approverId,
        subject: `Approval requested: ${input.title}`,
        body: input.description ?? `You have a pending approval request: ${input.title}`,
      });
    }

    return request;
  },

  async getByIdWithSteps(id: string) {
    const request = await approvalRepository.findByIdWithSteps(id);
    if (!request) throw new NotFoundError('Approval request not found');
    return request;
  },

  /**
   * Record an approve/reject decision for a specific step. Enforces
   * sequential ordering (a step at level N cannot be decided until all
   * steps at levels < N are APPROVED) and recomputes the overall
   * ApprovalRequest status once every required step has resolved.
   */
  async decide(
    stepId: string,
    approverId: string,
    decision: 'APPROVED' | 'REJECTED',
    comment?: string
  ): Promise<ApprovalStep> {
    const step = await approvalRepository.findStepById(stepId);
    if (!step) throw new NotFoundError('Approval step not found');
    if (step.approverId !== approverId) throw new ForbiddenError('You are not the assigned approver for this step');
    if (step.status !== 'PENDING') throw new ValidationError('This approval step has already been decided');

    const request = await approvalRepository.findByIdWithSteps(step.approvalRequestId);
    if (!request) throw new NotFoundError('Approval request not found');
    if (request.status !== 'PENDING') throw new ValidationError('This approval request is no longer pending');

    const isSequential = request.type === 'SEQUENTIAL' || request.type === 'MULTI_LEVEL';
    if (isSequential) {
      const lowerLevelsResolved = request.steps
        .filter((s) => s.level < step.level)
        .every((s) => s.status === 'APPROVED');
      if (!lowerLevelsResolved) {
        throw new ForbiddenError('Prior approval levels have not yet been approved');
      }
    }

    const updatedStep = await approvalRepository.updateStep(stepId, {
      status: decision,
      comment,
      decidedAt: new Date(),
    });

    await auditService.approvalDecided(
      approverId,
      request.organizationId,
      request.id,
      decision === 'APPROVED' ? 'approved' : 'rejected'
    );

    await this.recomputeStatus(request.id);

    // If sequential and this step approved, notify the next level's approver.
    if (isSequential && decision === 'APPROVED') {
      const refreshed = await approvalRepository.findByIdWithSteps(request.id);
      const nextStep = refreshed?.steps.find((s) => s.level === step.level + 1 && s.status === 'PENDING');
      if (nextStep) {
        await notificationService.send({
          organizationId: request.organizationId,
          userId: nextStep.approverId,
          channel: 'IN_APP',
          to: nextStep.approverId,
          subject: `Approval requested: ${request.title}`,
          body: `You have a pending approval request: ${request.title}`,
        });
      }
    }

    return updatedStep;
  },

  /**
   * Recompute and persist the parent ApprovalRequest.status from its steps'
   * current states. If this approval is tied to a workflow execution
   * (created by the `approval` action node) and reaches a terminal status,
   * resumes that execution's remaining graph via a lazy import of
   * `workflowExecutionService` (imported lazily here, not at module top
   * level, to avoid a circular import: workflowExecutionService ->
   * WorkflowEngine -> action executors -> approvalAction -> approvalService).
   */
  async recomputeStatus(approvalRequestId: string): Promise<ApprovalStatus> {
    const request = await approvalRepository.findByIdWithSteps(approvalRequestId);
    if (!request) throw new NotFoundError('Approval request not found');

    let status: ApprovalStatus = request.status;

    if (request.steps.some((s) => s.status === 'REJECTED')) {
      status = 'REJECTED';
    } else if (request.steps.every((s) => s.status === 'APPROVED')) {
      status = 'APPROVED';
    }

    if (status !== request.status) {
      await approvalRepository.update(approvalRequestId, { status, resolvedAt: new Date() });

      if (request.executionId && (status === 'APPROVED' || status === 'REJECTED')) {
        const { workflowExecutionService } = await import('@/services/workflowExecutionService');
        const { workflowExecutionRepository } = await import('@/repositories/workflowExecutionRepository');
        const execution = await workflowExecutionRepository.findByIdWithSteps(request.executionId);
        const approvalStep = execution?.steps.find(
          (s) => s.nodeType === 'approval' && (s.output as { approvalRequestId?: string } | null)?.approvalRequestId === approvalRequestId
        );
        if (approvalStep) {
          await workflowExecutionService.resumeAfterApproval(request.executionId, approvalStep.nodeId, status);
        }
      }
    }

    return status;
  },

  /** Checks for and processes overdue (timed-out) approval requests -- called by the escalation job. */
  async processTimeouts(): Promise<number> {
    const overdue = await approvalRepository.findOverdue(new Date());

    for (const request of overdue) {
      if (request.escalatedToId) {
        await approvalRepository.update(request.id, { status: 'ESCALATED' });
        await auditService.approvalEscalated(request.organizationId, request.id, request.escalatedToId);

        await notificationService.send({
          organizationId: request.organizationId,
          userId: request.escalatedToId,
          channel: 'IN_APP',
          to: request.escalatedToId,
          subject: `Approval escalated: ${request.title}`,
          body: `An overdue approval request has been escalated to you: ${request.title}`,
        });
      } else {
        await approvalRepository.update(request.id, { status: 'EXPIRED' });
      }
      logger.info('Approval request timed out', { approvalRequestId: request.id, escalated: !!request.escalatedToId });
    }

    return overdue.length;
  },

  async listPendingForApprover(approverId: string, organizationId: string) {
    return await approvalRepository.findPendingForApprover(approverId, organizationId);
  },

  async list(organizationId: string, options: { status?: ApprovalStatus; page: number; pageSize: number }) {
    return await approvalRepository.findByOrganization(organizationId, options);
  },
};
