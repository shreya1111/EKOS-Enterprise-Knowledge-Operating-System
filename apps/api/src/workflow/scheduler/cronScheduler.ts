import cron, { ScheduledTask } from 'node-cron';
import { WorkflowTrigger, Workflow } from '@prisma/client';
import { workflowTriggerRepository } from '@/repositories/workflowTriggerRepository';
import { workflowExecutionService } from '@/services/workflowExecutionService';
import { approvalService } from '@/workflow/approvals/approvalService';
import { notificationService } from '@/services/notificationService';
import { workflowConfig } from '@/config/workflowConfig';
import { logger } from '@/utils/logger';

/**
 * Job Scheduler: manages recurring/cron-based workflow triggers plus two
 * fixed-interval maintenance jobs (approval escalation checks, notification
 * retry sweep). Each SCHEDULED trigger's `config.cron` (a standard 5-field
 * cron expression) is registered as its own `node-cron` task; triggers are
 * re-synced from the database on a fixed interval so creating/editing/
 * deleting a scheduled trigger via the API takes effect without a server
 * restart.
 */
class CronScheduler {
  private workflowTasks = new Map<string, ScheduledTask>(); // triggerId -> task
  private maintenanceTasks: ScheduledTask[] = [];
  private resyncInterval: NodeJS.Timeout | null = null;

  async start(): Promise<void> {
    await this.resyncScheduledTriggers();
    this.resyncInterval = setInterval(() => {
      this.resyncScheduledTriggers().catch((error) =>
        logger.error('Failed to resync scheduled triggers', { error: (error as Error).message })
      );
    }, 60_000);

    // Approval escalation check
    this.maintenanceTasks.push(
      cron.schedule('*/5 * * * *', () => {
        approvalService
          .processTimeouts()
          .then((count) => {
            if (count > 0) logger.info('Processed overdue approval requests', { count });
          })
          .catch((error) => logger.error('Approval timeout processing failed', { error: (error as Error).message }));
      })
    );

    // Notification retry sweep
    this.maintenanceTasks.push(
      cron.schedule('*/1 * * * *', () => {
        notificationService
          .processRetries()
          .then((count) => {
            if (count > 0) logger.info('Processed notification retries', { count });
          })
          .catch((error) => logger.error('Notification retry sweep failed', { error: (error as Error).message }));
      })
    );

    logger.info('Cron scheduler started', { escalationIntervalMs: workflowConfig.approvals.escalationCheckIntervalMs });
  }

  async resyncScheduledTriggers(): Promise<void> {
    const triggers = await workflowTriggerRepository.findAllActiveScheduled();
    const activeTriggerIds = new Set(triggers.map((t) => t.id));

    // Stop tasks for triggers that no longer exist/are inactive.
    for (const [triggerId, task] of this.workflowTasks.entries()) {
      if (!activeTriggerIds.has(triggerId)) {
        task.stop();
        this.workflowTasks.delete(triggerId);
      }
    }

    // Register any new triggers.
    for (const trigger of triggers) {
      if (this.workflowTasks.has(trigger.id)) continue;

      const config = trigger.config as { cron?: string };
      if (!config.cron || !cron.validate(config.cron)) {
        logger.warn('Scheduled trigger has an invalid or missing cron expression; skipping', { triggerId: trigger.id });
        continue;
      }

      const triggerWithWorkflow = trigger as WorkflowTrigger & { workflow: Workflow };
      const workflowId = triggerWithWorkflow.workflowId;
      const organizationId = triggerWithWorkflow.workflow.organizationId;

      const task = cron.schedule(config.cron, () => {
        workflowExecutionService
          .start({
            workflowId,
            organizationId,
            triggerType: 'SCHEDULED',
            triggerPayload: { triggerId: trigger.id, firedAt: new Date().toISOString() },
          })
          .catch((error) => logger.error('Failed to start scheduled workflow execution', { triggerId: trigger.id, error: (error as Error).message }));
      });

      this.workflowTasks.set(trigger.id, task);
    }
  }

  stop(): void {
    for (const task of this.workflowTasks.values()) task.stop();
    for (const task of this.maintenanceTasks) task.stop();
    if (this.resyncInterval) clearInterval(this.resyncInterval);
  }
}

export const cronScheduler = new CronScheduler();
