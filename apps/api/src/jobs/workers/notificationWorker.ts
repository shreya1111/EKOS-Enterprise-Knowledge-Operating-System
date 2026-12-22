import { Worker, Job } from 'bullmq';
import { queueConnection } from '@/config/queueConnection';
import { NotificationRetryJobData } from '@/jobs/queues/notificationQueue';
import { notificationService } from '@/services/notificationService';
import { logger } from '@/utils/logger';

export function startNotificationWorker(): Worker<NotificationRetryJobData> {
  const worker = new Worker<NotificationRetryJobData>(
    'notification-dispatch',
    async (job: Job<NotificationRetryJobData>) => {
      await notificationService.dispatch(job.data.notificationId);
    },
    { connection: queueConnection, concurrency: 10 }
  );

  worker.on('failed', (job, error) => {
    logger.error('Notification dispatch job failed', { jobId: job?.id, error: error.message });
  });

  return worker;
}
