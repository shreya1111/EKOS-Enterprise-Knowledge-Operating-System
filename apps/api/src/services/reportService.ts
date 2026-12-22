import path from 'path';
import fs from 'fs/promises';
import { Report, ReportFormat, ReportType } from '@prisma/client';
import { reportRepository } from '@/repositories/reportRepository';
import { reportDataProvider } from '@/reports/generators/reportDataProvider';
import { generateCsv } from '@/reports/generators/csvGenerator';
import { generateExcel } from '@/reports/generators/excelGenerator';
import { generatePdf } from '@/reports/generators/pdfGenerator';
import { workflowConfig } from '@/config/workflowConfig';
import { enqueueReportGeneration } from '@/jobs/queues/reportQueue';
import { NotFoundError } from '@/utils/errors';

interface RequestReportInput {
  organizationId: string;
  requestedById: string;
  type: ReportType;
  format: ReportFormat;
  name: string;
  filters?: Record<string, unknown>;
}

function extensionFor(format: ReportFormat): string {
  switch (format) {
    case 'PDF':
      return 'pdf';
    case 'EXCEL':
      return 'xlsx';
    case 'CSV':
      return 'csv';
  }
}

export const reportService = {
  async request(input: RequestReportInput): Promise<Report> {
    const report = await reportRepository.create({
      organization: { connect: { id: input.organizationId } },
      requestedBy: { connect: { id: input.requestedById } },
      type: input.type,
      format: input.format,
      name: input.name,
      filters: (input.filters ?? {}) as never,
    });

    // Enqueue generation onto the BullMQ report-generation queue; status is
    // tracked on the Report row so the caller can poll GET /reports/:id
    // rather than blocking the HTTP request on potentially slow PDF/Excel
    // rendering (see jobs/workers/reportWorker.ts for the consumer).
    await enqueueReportGeneration(report.id);

    return report;
  },

  async generate(reportId: string): Promise<void> {
    const report = await reportRepository.findById(reportId);
    if (!report) throw new NotFoundError('Report not found');

    await reportRepository.markGenerating(reportId);

    try {
      const data = await reportDataProvider.gather(
        report.type,
        report.organizationId,
        (report.filters as Record<string, unknown>) ?? {}
      );

      let buffer: Buffer;
      if (report.format === 'PDF') {
        buffer = await generatePdf(data);
      } else if (report.format === 'EXCEL') {
        buffer = await generateExcel(data);
      } else {
        buffer = Buffer.from(generateCsv(data), 'utf-8');
      }

      await fs.mkdir(workflowConfig.reports.storagePath, { recursive: true });
      const fileName = `${reportId}.${extensionFor(report.format)}`;
      const filePath = path.join(workflowConfig.reports.storagePath, fileName);
      await fs.writeFile(filePath, buffer);

      await reportRepository.markCompleted(reportId, filePath);
    } catch (error) {
      await reportRepository.markFailed(reportId, (error as Error).message);
      throw error;
    }
  },

  async getById(id: string): Promise<Report> {
    const report = await reportRepository.findById(id);
    if (!report) throw new NotFoundError('Report not found');
    return report;
  },

  async list(organizationId: string, page: number, pageSize: number) {
    return await reportRepository.findByOrganization(organizationId, { page, pageSize });
  },

  async readFile(report: Report): Promise<Buffer> {
    if (!report.filePath) throw new NotFoundError('Report file is not yet available');
    return await fs.readFile(report.filePath);
  },
};
