import { prisma } from '@/config/database';
import { WorkflowTrigger, Prisma, TriggerType } from '@prisma/client';

export const workflowTriggerRepository = {
  async create(data: Prisma.WorkflowTriggerCreateInput): Promise<WorkflowTrigger> {
    return await prisma.workflowTrigger.create({ data });
  },

  async findById(id: string): Promise<WorkflowTrigger | null> {
    return await prisma.workflowTrigger.findFirst({ where: { id, deletedAt: null } });
  },

  async findByWorkflow(workflowId: string): Promise<WorkflowTrigger[]> {
    return await prisma.workflowTrigger.findMany({
      where: { workflowId, deletedAt: null },
    });
  },

  /** Find all active triggers of a given type across ALL organizations' workflows -- used by the event dispatcher. */
  async findActiveByType(type: TriggerType): Promise<WorkflowTrigger[]> {
    return await prisma.workflowTrigger.findMany({
      where: {
        type,
        isActive: true,
        deletedAt: null,
        workflow: { status: 'PUBLISHED', deletedAt: null },
      },
      include: { workflow: true },
    });
  },

  async findAllActiveScheduled(): Promise<WorkflowTrigger[]> {
    return await prisma.workflowTrigger.findMany({
      where: {
        type: 'SCHEDULED',
        isActive: true,
        deletedAt: null,
        workflow: { status: 'PUBLISHED', deletedAt: null },
      },
      include: { workflow: true },
    });
  },

  async findByWebhookPath(path: string): Promise<WorkflowTrigger | null> {
    // config.path is stored as JSON; Prisma's JSON path filter works on Postgres.
    return await prisma.workflowTrigger.findFirst({
      where: {
        type: 'WEBHOOK',
        isActive: true,
        deletedAt: null,
        config: { path: { equals: path } } as unknown as Prisma.JsonFilter,
        workflow: { status: 'PUBLISHED', deletedAt: null },
      },
      include: { workflow: true },
    });
  },

  async update(id: string, data: Prisma.WorkflowTriggerUpdateInput): Promise<WorkflowTrigger> {
    return await prisma.workflowTrigger.update({ where: { id }, data });
  },

  async softDelete(id: string): Promise<WorkflowTrigger> {
    return await prisma.workflowTrigger.update({
      where: { id },
      data: { deletedAt: new Date(), isActive: false },
    });
  },
};
