import { Queue } from 'bullmq';
import { queueConnection } from '@/config/queueConnection';

export interface ReportGenerationJobData {
  reportId: string;
}

/** Queue for report generation jobs (PDF/Excel rendering can be slow; keep it off the request thread). */
export const reportQueue = new Queue<ReportGenerationJobData>('report-generation', {
  connection: queueConnection,
  defaultJobOptions: {
    attempts: 2,
    backoff: { type: 'fixed', delay: 5000 },
    removeOnComplete: { age: 7 * 24 * 60 * 60 },
    removeOnFail: false,
  },
});

export async function enqueueReportGeneration(reportId: string) {
  return await reportQueue.add('generate', { reportId });
}
