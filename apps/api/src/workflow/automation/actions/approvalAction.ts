import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { approvalService } from '@/workflow/approvals/approvalService';
import { ApprovalType } from '@prisma/client';

/**
 * "Approval" node: creates an ApprovalRequest and PAUSES this execution path
 * (the workflow engine treats a pending approval as a terminal state for
 * this branch -- see workflowEngine.ts's handling of node type 'approval').
 * The execution resumes when `approvalService.decide()` is called via the
 * Approval Center API, which the engine listens for by re-invoking the
 * workflow's remaining nodes from the approval node's outgoing edge.
 */
class ApprovalAction implements ActionExecutor {
  readonly type = 'approval';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      title: string;
      description?: string;
      type: ApprovalType;
      approverIds: string[];
      timeoutHours?: number;
      escalateToId?: string;
    };

    if (!context.triggeredById) {
      return { output: null, error: 'approval node requires a resolvable triggeredById (requester) in the execution context' };
    }

    const request = await approvalService.create({
      organizationId: context.organizationId,
      executionId: context.executionId,
      title: config.title,
      description: config.description,
      type: config.type,
      requestedById: context.triggeredById,
      approverIds: config.approverIds,
      timeoutHours: config.timeoutHours,
      escalateToId: config.escalateToId,
    });

    return { output: { approvalRequestId: request.id, status: request.status } };
  }
}

actionExecutorRegistry.register(new ApprovalAction());
