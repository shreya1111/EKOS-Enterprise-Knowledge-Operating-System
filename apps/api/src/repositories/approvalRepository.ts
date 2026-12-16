import { prisma } from '@/config/database';
import {
  ApprovalRequest,
  ApprovalStep,
  Prisma,
  ApprovalStatus,
  ApprovalStepStatus,
} from '@prisma/client';

export const approvalRepository = {
  async create(data: Prisma.ApprovalRequestCreateInput): Promise<ApprovalRequest> {
    return await prisma.approvalRequest.create({ data });
  },

  async findById(id: string): Promise<ApprovalRequest | null> {
    return await prisma.approvalRequest.findUnique({ where: { id } });
  },

  async findByIdWithSteps(id: string) {
    return await prisma.approvalRequest.findUnique({
      where: { id },
      include: { steps: { orderBy: [{ level: 'asc' }, { createdAt: 'asc' }] } },
    });
  },

  async findByOrganization(
    organizationId: string,
    options: { status?: ApprovalStatus; page: number; pageSize: number }
  ): Promise<{ requests: ApprovalRequest[]; total: number }> {
    const where: Prisma.ApprovalRequestWhereInput = {
      organizationId,
      ...(options.status ? { status: options.status } : {}),
    };

    const [requests, total] = await Promise.all([
      prisma.approvalRequest.findMany({
        where,
        orderBy: { createdAt: 'desc' },
        skip: (options.page - 1) * options.pageSize,
        take: options.pageSize,
        include: { steps: true },
      }),
      prisma.approvalRequest.count({ where }),
    ]);

    return { requests, total };
  },

  /** Pending approval steps assigned to a specific approver -- powers the Approval Center inbox. */
  async findPendingForApprover(approverId: string, organizationId: string): Promise<ApprovalStep[]> {
    return await prisma.approvalStep.findMany({
      where: {
        approverId,
        status: 'PENDING',
        approvalRequest: { organizationId, status: 'PENDING' },
      },
      include: { approvalRequest: true },
      orderBy: { createdAt: 'asc' },
    });
  },

  async findOverdue(now: Date): Promise<ApprovalRequest[]> {
    return await prisma.approvalRequest.findMany({
      where: { status: 'PENDING', timeoutAt: { lte: now } },
      include: { steps: true },
    });
  },

  async createStep(data: Prisma.ApprovalStepCreateInput): Promise<ApprovalStep> {
    return await prisma.approvalStep.create({ data });
  },

  async findStepById(id: string): Promise<ApprovalStep | null> {
    return await prisma.approvalStep.findUnique({ where: { id } });
  },

  async updateStep(id: string, data: Prisma.ApprovalStepUpdateInput): Promise<ApprovalStep> {
    return await prisma.approvalStep.update({ where: { id }, data });
  },

  async update(id: string, data: Prisma.ApprovalRequestUpdateInput): Promise<ApprovalRequest> {
    return await prisma.approvalRequest.update({ where: { id }, data });
  },

  async statsByStatus(organizationId: string, since?: Date): Promise<Record<string, number>> {
    const results = await prisma.approvalRequest.groupBy({
      by: ['status'],
      where: { organizationId, ...(since ? { createdAt: { gte: since } } : {}) },
      _count: { status: true },
    });
    return results.reduce((acc, r) => {
      acc[r.status] = r._count.status;
      return acc;
    }, {} as Record<string, number>);
  },
};
