import { Worker, Job } from 'bullmq';
import { queueConnection } from '@/config/queueConnection';
import { ReportGenerationJobData } from '@/jobs/queues/reportQueue';
import { reportService } from '@/services/reportService';
import { logger } from '@/utils/logger';

export function startReportWorker(): Worker<ReportGenerationJobData> {
  const worker = new Worker<ReportGenerationJobData>(
    'report-generation',
    async (job: Job<ReportGenerationJobData>) => {
      await reportService.generate(job.data.reportId);
    },
    { connection: queueConnection, concurrency: 2 }
  );

  worker.on('failed', (job, error) => {
    logger.error('Report generation job failed', { jobId: job?.id, error: error.message });
  });

  return worker;
}
