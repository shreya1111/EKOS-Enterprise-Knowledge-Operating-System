import { auditLogRepository } from '@/repositories/auditLogRepository';

interface RecordAuditInput {
  userId?: string;
  organizationId?: string;
  action: string;
  resource: string;
  resourceId?: string;
  metadata?: Record<string, unknown>;
  ipAddress?: string;
  userAgent?: string;
}

/**
 * Thin wrapper over the existing `auditLogRepository` (Phase 1) providing
 * Phase 5-specific convenience methods for workflow/approval/task/
 * notification events, per the required audit tracking list: Workflow
 * Created/Updated/Executed/Failed, Approval History, Task Assignment,
 * Notification History.
 */
export const auditService = {
  async record(input: RecordAuditInput): Promise<void> {
    await auditLogRepository.create({
      user: input.userId ? { connect: { id: input.userId } } : undefined,
      organization: input.organizationId ? { connect: { id: input.organizationId } } : undefined,
      action: input.action,
      resource: input.resource,
      resourceId: input.resourceId,
      metadata: input.metadata as never,
      ipAddress: input.ipAddress,
      userAgent: input.userAgent,
    });
  },

  workflowCreated(userId: string, organizationId: string, workflowId: string) {
    return this.record({ userId, organizationId, action: 'workflow.created', resource: 'workflow', resourceId: workflowId });
  },

  workflowUpdated(userId: string, organizationId: string, workflowId: string, changes?: Record<string, unknown>) {
    return this.record({
      userId,
      organizationId,
      action: 'workflow.updated',
      resource: 'workflow',
      resourceId: workflowId,
      metadata: changes,
    });
  },

  workflowPublished(userId: string, organizationId: string, workflowId: string, version: number) {
    return this.record({
      userId,
      organizationId,
      action: 'workflow.published',
      resource: 'workflow',
      resourceId: workflowId,
      metadata: { version },
    });
  },

  workflowRolledBack(userId: string, organizationId: string, workflowId: string, toVersion: number) {
    return this.record({
      userId,
      organizationId,
      action: 'workflow.rolled_back',
      resource: 'workflow',
      resourceId: workflowId,
      metadata: { toVersion },
    });
  },

  workflowExecuted(organizationId: string, workflowId: string, executionId: string, triggeredById?: string) {
    return this.record({
      userId: triggeredById,
      organizationId,
      action: 'workflow.executed',
      resource: 'workflow_execution',
      resourceId: executionId,
      metadata: { workflowId },
    });
  },

  workflowFailed(organizationId: string, workflowId: string, executionId: string, error: string) {
    return this.record({
      organizationId,
      action: 'workflow.failed',
      resource: 'workflow_execution',
      resourceId: executionId,
      metadata: { workflowId, error },
    });
  },

  approvalDecided(userId: string, organizationId: string, approvalRequestId: string, decision: 'approved' | 'rejected') {
    return this.record({
      userId,
      organizationId,
      action: `approval.${decision}`,
      resource: 'approval_request',
      resourceId: approvalRequestId,
    });
  },

  approvalEscalated(organizationId: string, approvalRequestId: string, escalatedToId: string) {
    return this.record({
      organizationId,
      action: 'approval.escalated',
      resource: 'approval_request',
      resourceId: approvalRequestId,
      metadata: { escalatedToId },
    });
  },

  taskAssigned(userId: string, organizationId: string, taskId: string, assignedToId: string) {
    return this.record({
      userId,
      organizationId,
      action: 'task.assigned',
      resource: 'workflow_task',
      resourceId: taskId,
      metadata: { assignedToId },
    });
  },

  notificationSent(organizationId: string, notificationId: string, channel: string) {
    return this.record({
      organizationId,
      action: 'notification.sent',
      resource: 'notification',
      resourceId: notificationId,
      metadata: { channel },
    });
  },
};
