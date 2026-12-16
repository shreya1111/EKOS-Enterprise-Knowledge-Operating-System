import { prisma } from '@/config/database';
import { WorkflowTask, Prisma, TaskStatus } from '@prisma/client';

export const workflowTaskRepository = {
  async create(data: Prisma.WorkflowTaskCreateInput): Promise<WorkflowTask> {
    return await prisma.workflowTask.create({ data });
  },

  async findById(id: string): Promise<WorkflowTask | null> {
    return await prisma.workflowTask.findUnique({ where: { id } });
  },

  async findByOrganization(
    organizationId: string,
    options: { status?: TaskStatus; assignedToId?: string; page: number; pageSize: number }
  ): Promise<{ tasks: WorkflowTask[]; total: number }> {
    const where: Prisma.WorkflowTaskWhereInput = {
      organizationId,
      ...(options.status ? { status: options.status } : {}),
      ...(options.assignedToId ? { assignedToId: options.assignedToId } : {}),
    };

    const [tasks, total] = await Promise.all([
      prisma.workflowTask.findMany({
        where,
        orderBy: { createdAt: 'desc' },
        skip: (options.page - 1) * options.pageSize,
        take: options.pageSize,
      }),
      prisma.workflowTask.count({ where }),
    ]);

    return { tasks, total };
  },

  async update(id: string, data: Prisma.WorkflowTaskUpdateInput): Promise<WorkflowTask> {
    return await prisma.workflowTask.update({ where: { id }, data });
  },

  async markCompleted(id: string): Promise<WorkflowTask> {
    return await prisma.workflowTask.update({
      where: { id },
      data: { status: 'COMPLETED', completedAt: new Date() },
    });
  },

  async completionRate(organizationId: string, since?: Date): Promise<{ total: number; completed: number }> {
    const where: Prisma.WorkflowTaskWhereInput = {
      organizationId,
      ...(since ? { createdAt: { gte: since } } : {}),
    };
    const [total, completed] = await Promise.all([
      prisma.workflowTask.count({ where }),
      prisma.workflowTask.count({ where: { ...where, status: 'COMPLETED' } }),
    ]);
    return { total, completed };
  },
};
