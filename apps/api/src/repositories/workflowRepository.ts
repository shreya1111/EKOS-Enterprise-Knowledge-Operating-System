import { prisma } from '@/config/database';
import { Workflow, WorkflowVersion, Prisma, WorkflowStatus } from '@prisma/client';

export const workflowRepository = {
  async create(data: Prisma.WorkflowCreateInput): Promise<Workflow> {
    return await prisma.workflow.create({ data });
  },

  async findById(id: string): Promise<Workflow | null> {
    return await prisma.workflow.findFirst({
      where: { id, deletedAt: null },
    });
  },

  async findByIdWithVersions(id: string) {
    return await prisma.workflow.findFirst({
      where: { id, deletedAt: null },
      include: {
        versions: { orderBy: { version: 'desc' } },
        triggers: { where: { deletedAt: null } },
      },
    });
  },

  async findByOrganization(
    organizationId: string,
    options: { status?: WorkflowStatus; isTemplate?: boolean; page: number; pageSize: number }
  ): Promise<{ workflows: Workflow[]; total: number }> {
    const where: Prisma.WorkflowWhereInput = {
      organizationId,
      deletedAt: null,
      ...(options.status ? { status: options.status } : {}),
      ...(options.isTemplate !== undefined ? { isTemplate: options.isTemplate } : {}),
    };

    const [workflows, total] = await Promise.all([
      prisma.workflow.findMany({
        where,
        orderBy: { updatedAt: 'desc' },
        skip: (options.page - 1) * options.pageSize,
        take: options.pageSize,
      }),
      prisma.workflow.count({ where }),
    ]);

    return { workflows, total };
  },

  async update(id: string, data: Prisma.WorkflowUpdateInput): Promise<Workflow> {
    return await prisma.workflow.update({ where: { id }, data });
  },

  async softDelete(id: string): Promise<Workflow> {
    return await prisma.workflow.update({
      where: { id },
      data: { deletedAt: new Date() },
    });
  },

  async createVersion(data: Prisma.WorkflowVersionCreateInput): Promise<WorkflowVersion> {
    return await prisma.workflowVersion.create({ data });
  },

  async findVersion(workflowId: string, version: number): Promise<WorkflowVersion | null> {
    return await prisma.workflowVersion.findUnique({
      where: { workflowId_version: { workflowId, version } },
    });
  },

  async findVersionById(versionId: string): Promise<WorkflowVersion | null> {
    return await prisma.workflowVersion.findUnique({ where: { id: versionId } });
  },

  async findLatestVersion(workflowId: string): Promise<WorkflowVersion | null> {
    return await prisma.workflowVersion.findFirst({
      where: { workflowId },
      orderBy: { version: 'desc' },
    });
  },

  async findCurrentVersion(workflow: Workflow): Promise<WorkflowVersion | null> {
    return await prisma.workflowVersion.findUnique({
      where: { workflowId_version: { workflowId: workflow.id, version: workflow.currentVersion } },
    });
  },

  async listVersions(workflowId: string): Promise<WorkflowVersion[]> {
    return await prisma.workflowVersion.findMany({
      where: { workflowId },
      orderBy: { version: 'desc' },
    });
  },

  async publishVersion(versionId: string, publishedById: string): Promise<WorkflowVersion> {
    return await prisma.workflowVersion.update({
      where: { id: versionId },
      data: { isPublished: true, publishedById, publishedAt: new Date() },
    });
  },

  async setCurrentVersion(workflowId: string, version: number): Promise<Workflow> {
    return await prisma.workflow.update({
      where: { id: workflowId },
      data: { currentVersion: version },
    });
  },
};
