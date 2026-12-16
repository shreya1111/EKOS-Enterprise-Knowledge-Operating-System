import { prisma } from '@/config/database';
import { Report, Prisma, ReportStatus } from '@prisma/client';

export const reportRepository = {
  async create(data: Prisma.ReportCreateInput): Promise<Report> {
    return await prisma.report.create({ data });
  },

  async findById(id: string): Promise<Report | null> {
    return await prisma.report.findUnique({ where: { id } });
  },

  async findByOrganization(
    organizationId: string,
    options: { page: number; pageSize: number }
  ): Promise<{ reports: Report[]; total: number }> {
    const where: Prisma.ReportWhereInput = { organizationId };

    const [reports, total] = await Promise.all([
      prisma.report.findMany({
        where,
        orderBy: { createdAt: 'desc' },
        skip: (options.page - 1) * options.pageSize,
        take: options.pageSize,
      }),
      prisma.report.count({ where }),
    ]);

    return { reports, total };
  },

  async update(id: string, data: Prisma.ReportUpdateInput): Promise<Report> {
    return await prisma.report.update({ where: { id }, data });
  },

  async markGenerating(id: string): Promise<Report> {
    return await prisma.report.update({ where: { id }, data: { status: 'GENERATING' } });
  },

  async markCompleted(id: string, filePath: string): Promise<Report> {
    return await prisma.report.update({
      where: { id },
      data: { status: 'COMPLETED', filePath, completedAt: new Date() },
    });
  },

  async markFailed(id: string, errorMessage: string): Promise<Report> {
    return await prisma.report.update({
      where: { id },
      data: { status: 'FAILED', errorMessage, completedAt: new Date() },
    });
  },
};
