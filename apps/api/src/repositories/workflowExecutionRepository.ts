import { prisma } from '@/config/database';
import {
  WorkflowExecution,
  WorkflowExecutionStep,
  Prisma,
  ExecutionStatus,
  StepStatus,
} from '@prisma/client';

export const workflowExecutionRepository = {
  async create(data: Prisma.WorkflowExecutionCreateInput): Promise<WorkflowExecution> {
    return await prisma.workflowExecution.create({ data });
  },

  async findById(id: string): Promise<WorkflowExecution | null> {
    return await prisma.workflowExecution.findUnique({ where: { id } });
  },

  async findByIdWithSteps(id: string) {
    return await prisma.workflowExecution.findUnique({
      where: { id },
      include: { steps: { orderBy: { createdAt: 'asc' } }, tasks: true, approvalRequests: true },
    });
  },

  async findByOrganization(
    organizationId: string,
    options: { workflowId?: string; status?: ExecutionStatus; page: number; pageSize: number }
  ): Promise<{ executions: WorkflowExecution[]; total: number }> {
    const where: Prisma.WorkflowExecutionWhereInput = {
      organizationId,
      ...(options.workflowId ? { workflowId: options.workflowId } : {}),
      ...(options.status ? { status: options.status } : {}),
    };

    const [executions, total] = await Promise.all([
      prisma.workflowExecution.findMany({
        where,
        orderBy: { createdAt: 'desc' },
        skip: (options.page - 1) * options.pageSize,
        take: options.pageSize,
        include: { workflow: { select: { name: true } } },
      }),
      prisma.workflowExecution.count({ where }),
    ]);

    return { executions, total };
  },

  async update(id: string, data: Prisma.WorkflowExecutionUpdateInput): Promise<WorkflowExecution> {
    return await prisma.workflowExecution.update({ where: { id }, data });
  },

  async markRunning(id: string): Promise<WorkflowExecution> {
    return await prisma.workflowExecution.update({
      where: { id },
      data: { status: 'RUNNING', startedAt: new Date() },
    });
  },

  async markCompleted(id: string, output: Record<string, unknown>): Promise<WorkflowExecution> {
    const execution = await prisma.workflowExecution.findUniqueOrThrow({ where: { id } });
    const durationMs = execution.startedAt ? Date.now() - execution.startedAt.getTime() : null;
    return await prisma.workflowExecution.update({
      where: { id },
      data: { status: 'COMPLETED', output: output as never, completedAt: new Date(), durationMs },
    });
  },

  async markFailed(id: string, error: string): Promise<WorkflowExecution> {
    const execution = await prisma.workflowExecution.findUniqueOrThrow({ where: { id } });
    const durationMs = execution.startedAt ? Date.now() - execution.startedAt.getTime() : null;
    return await prisma.workflowExecution.update({
      where: { id },
      data: { status: 'FAILED', error, completedAt: new Date(), durationMs },
    });
  },

  async markCancelled(id: string): Promise<WorkflowExecution> {
    return await prisma.workflowExecution.update({
      where: { id },
      data: { status: 'CANCELLED', completedAt: new Date() },
    });
  },

  async createStep(data: Prisma.WorkflowExecutionStepCreateInput): Promise<WorkflowExecutionStep> {
    return await prisma.workflowExecutionStep.create({ data });
  },

  async updateStep(id: string, data: Prisma.WorkflowExecutionStepUpdateInput): Promise<WorkflowExecutionStep> {
    return await prisma.workflowExecutionStep.update({ where: { id }, data });
  },

  async findSteps(executionId: string): Promise<WorkflowExecutionStep[]> {
    return await prisma.workflowExecutionStep.findMany({
      where: { executionId },
      orderBy: { createdAt: 'asc' },
    });
  },

  // -------------------------------------------------------------------------
  // Analytics aggregation queries
  // -------------------------------------------------------------------------

  async countByStatus(organizationId: string, since?: Date): Promise<Record<string, number>> {
    const results = await prisma.workflowExecution.groupBy({
      by: ['status'],
      where: { organizationId, ...(since ? { createdAt: { gte: since } } : {}) },
      _count: { status: true },
    });
    return results.reduce((acc, r) => {
      acc[r.status] = r._count.status;
      return acc;
    }, {} as Record<string, number>);
  },

  async averageDurationMs(organizationId: string, since?: Date): Promise<number | null> {
    const result = await prisma.workflowExecution.aggregate({
      where: {
        organizationId,
        status: 'COMPLETED',
        durationMs: { not: null },
        ...(since ? { createdAt: { gte: since } } : {}),
      },
      _avg: { durationMs: true },
    });
    return result._avg.durationMs;
  },

  async executionsPerDay(organizationId: string, since: Date): Promise<Array<{ day: Date; count: bigint }>> {
    return await prisma.$queryRaw<Array<{ day: Date; count: bigint }>>`
      SELECT date_trunc('day', "createdAt") AS day, COUNT(*)::bigint AS count
      FROM "workflow_executions"
      WHERE "organizationId" = ${organizationId} AND "createdAt" >= ${since}
      GROUP BY day
      ORDER BY day ASC
    `;
  },
};
