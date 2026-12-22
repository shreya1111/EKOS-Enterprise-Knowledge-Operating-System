import { Worker, Job } from 'bullmq';
import { queueConnection } from '@/config/queueConnection';
import { workflowConfig } from '@/config/workflowConfig';
import { WorkflowExecutionJobData } from '@/jobs/queues/workflowQueue';
import { workflowExecutionService } from '@/services/workflowExecutionService';
import { workflowRepository } from '@/repositories/workflowRepository';
import { workflowExecutionRepository } from '@/repositories/workflowExecutionRepository';
import { WorkflowDefinition } from '@/types/workflow';
import { logger } from '@/utils/logger';

/**
 * BullMQ worker that processes the `workflow-execution` queue. Each job
 * creates the WorkflowExecution row (if not already created by the trigger
 * dispatcher) and runs the engine. `concurrency` bounds how many workflow
 * executions run in parallel per worker process (Parallel Jobs requirement).
 */
export function startWorkflowWorker(): Worker<WorkflowExecutionJobData> {
  const worker = new Worker<WorkflowExecutionJobData>(
    'workflow-execution',
    async (job: Job<WorkflowExecutionJobData>) => {
      const { workflowId, organizationId, triggerType, triggerPayload, triggeredById, accessToken } = job.data;

      const workflow = await workflowRepository.findById(workflowId);
      if (!workflow || workflow.status !== 'PUBLISHED') {
        logger.warn('Skipping execution for non-published or missing workflow', { workflowId });
        return;
      }

      const version = await workflowRepository.findCurrentVersion(workflow);
      if (!version) {
        logger.warn('Workflow has no current published version; skipping', { workflowId });
        return;
      }

      const execution = await workflowExecutionRepository.create({
        workflow: { connect: { id: workflow.id } },
        workflowVersion: { connect: { id: version.id } },
        organization: { connect: { id: organizationId } },
        triggerType,
        ...(triggeredById ? { triggeredBy: { connect: { id: triggeredById } } } : {}),
        input: triggerPayload as never,
      });

      await workflowExecutionService.execute(execution.id, version.definition as unknown as WorkflowDefinition, {
        organizationId,
        triggerPayload,
        triggeredById,
        accessToken,
      });
    },
    {
      connection: queueConnection,
      concurrency: workflowConfig.queue.concurrency,
    }
  );

  worker.on('failed', (job, error) => {
    logger.error('Workflow execution job failed', { jobId: job?.id, error: error.message });
  });

  worker.on('completed', (job) => {
    logger.info('Workflow execution job completed', { jobId: job.id });
  });

  return worker;
}
