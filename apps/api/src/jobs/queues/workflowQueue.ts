import { Queue } from 'bullmq';
import { queueConnection } from '@/config/queueConnection';
import { workflowConfig } from '@/config/workflowConfig';
import { TriggerType } from '@prisma/client';

export interface WorkflowExecutionJobData {
  workflowId: string;
  organizationId: string;
  triggerType: TriggerType;
  triggerPayload: Record<string, unknown>;
  triggeredById?: string;
  accessToken?: string;
}

/**
 * Primary job queue: every workflow execution (regardless of trigger type)
 * is enqueued here rather than run inline on the HTTP request thread, so
 * slow AI calls / notification sends / approval creation never block the
 * API and benefit from BullMQ's retry/backoff/dead-letter handling.
 */
export const workflowQueue = new Queue<WorkflowExecutionJobData>('workflow-execution', {
  connection: queueConnection,
  defaultJobOptions: {
    attempts: workflowConfig.queue.maxRetries,
    backoff: { type: 'exponential', delay: workflowConfig.queue.backoffDelayMs },
    removeOnComplete: { age: 7 * 24 * 60 * 60, count: 1000 }, // keep 7 days / last 1000
    removeOnFail: false, // failed jobs stay visible for the Dead Letter Queue view
  },
});

export async function enqueueWorkflowExecution(
  data: WorkflowExecutionJobData,
  options?: { priority?: number; delay?: number }
) {
  return await workflowQueue.add('execute', data, {
    priority: options?.priority,
    delay: options?.delay,
  });
}
