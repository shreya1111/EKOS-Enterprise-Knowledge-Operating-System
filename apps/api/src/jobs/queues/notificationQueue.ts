import { Queue } from 'bullmq';
import { queueConnection } from '@/config/queueConnection';
import { workflowConfig } from '@/config/workflowConfig';

export interface NotificationRetryJobData {
  notificationId: string;
}

/** Queue for individual notification dispatch/retry jobs (separate from the periodic sweep job in scheduler/). */
export const notificationQueue = new Queue<NotificationRetryJobData>('notification-dispatch', {
  connection: queueConnection,
  defaultJobOptions: {
    attempts: workflowConfig.notifications.maxRetries,
    backoff: { type: 'exponential', delay: workflowConfig.notifications.retryDelayMs },
    removeOnComplete: { age: 3 * 24 * 60 * 60 },
    removeOnFail: false,
  },
});

export async function enqueueNotificationDispatch(notificationId: string, delay?: number) {
  return await notificationQueue.add('dispatch', { notificationId }, { delay });
}
