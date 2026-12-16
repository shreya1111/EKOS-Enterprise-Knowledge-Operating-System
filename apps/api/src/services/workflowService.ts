import { Workflow, WorkflowStatus, TriggerType } from '@prisma/client';
import { workflowRepository } from '@/repositories/workflowRepository';
import { workflowTriggerRepository } from '@/repositories/workflowTriggerRepository';
import { validateWorkflowDefinition } from '@/workflow/engine/workflowValidator';
import { auditService } from '@/audit/auditService';
import { WorkflowDefinition } from '@/types/workflow';
import { NotFoundError, ValidationError } from '@/utils/errors';

interface CreateWorkflowInput {
  organizationId: string;
  createdById: string;
  name: string;
  description?: string;
  category?: string;
  tags?: string[];
  isTemplate?: boolean;
  definition?: WorkflowDefinition;
}

interface UpdateWorkflowInput {
  name?: string;
  description?: string;
  category?: string;
  tags?: string[];
}

const EMPTY_DEFINITION: WorkflowDefinition = { nodes: [], edges: [] };

export const workflowService = {
  /** Workflow Creation: creates the Workflow row plus its version 1 (draft) definition. */
  async create(input: CreateWorkflowInput): Promise<Workflow> {
    const workflow = await workflowRepository.create({
      organization: { connect: { id: input.organizationId } },
      createdBy: { connect: { id: input.createdById } },
      name: input.name,
      description: input.description,
      category: input.category,
      tags: input.tags ?? [],
      isTemplate: input.isTemplate ?? false,
    });

    await workflowRepository.createVersion({
      workflow: { connect: { id: workflow.id } },
      version: 1,
      definition: (input.definition ?? EMPTY_DEFINITION) as never,
      createdBy: { connect: { id: input.createdById } },
    });

    await auditService.workflowCreated(input.createdById, input.organizationId, workflow.id);

    return workflow;
  },

  async getById(id: string): Promise<Workflow> {
    const workflow = await workflowRepository.findById(id);
    if (!workflow) throw new NotFoundError('Workflow not found');
    return workflow;
  },

  async getByIdWithVersions(id: string) {
    const workflow = await workflowRepository.findByIdWithVersions(id);
    if (!workflow) throw new NotFoundError('Workflow not found');
    return workflow;
  },

  async list(
    organizationId: string,
    options: { status?: WorkflowStatus; isTemplate?: boolean; page: number; pageSize: number }
  ) {
    return await workflowRepository.findByOrganization(organizationId, options);
  },

  /** Workflow Editing: updates metadata AND/OR creates a new draft version if `definition` is provided. */
  async update(id: string, userId: string, organizationId: string, input: UpdateWorkflowInput & { definition?: WorkflowDefinition }): Promise<Workflow> {
    const workflow = await this.getById(id);

    const { definition, ...metadata } = input;

    const updated = await workflowRepository.update(id, metadata);

    if (definition) {
      const latest = await workflowRepository.findLatestVersion(id);
      const nextVersionNumber = (latest?.version ?? 0) + 1;

      await workflowRepository.createVersion({
        workflow: { connect: { id } },
        version: nextVersionNumber,
        definition: definition as never,
        createdBy: { connect: { id: userId } },
      });

      // Editing always creates a NEW draft version rather than mutating a
      // published one, so already-running executions keep referencing the
      // exact version they started with (see WorkflowVersion immutability
      // note on the Prisma model) -- currentVersion is only advanced by
      // `publish()`, not by `update()`.
    }

    await auditService.workflowUpdated(userId, organizationId, id, metadata as never);

    return updated;
  },

  /** Workflow Publishing: validates the target version's graph, marks it published, and advances currentVersion. */
  async publish(workflowId: string, userId: string, organizationId: string, version?: number): Promise<Workflow> {
    const workflow = await this.getById(workflowId);
    const targetVersion = version
      ? await workflowRepository.findVersion(workflowId, version)
      : await workflowRepository.findLatestVersion(workflowId);

    if (!targetVersion) throw new NotFoundError('Workflow version not found');

    validateWorkflowDefinition(targetVersion.definition as unknown as WorkflowDefinition);

    await workflowRepository.publishVersion(targetVersion.id, userId);
    const updated = await workflowRepository.setCurrentVersion(workflowId, targetVersion.version);
    await workflowRepository.update(workflowId, { status: 'PUBLISHED' });

    await auditService.workflowPublished(userId, organizationId, workflowId, targetVersion.version);

    return { ...updated, status: 'PUBLISHED' as WorkflowStatus };
  },

  /** Workflow Rollback: points currentVersion back at a prior (already-published) version. */
  async rollback(workflowId: string, userId: string, organizationId: string, toVersion: number): Promise<Workflow> {
    const workflow = await this.getById(workflowId);
    const targetVersion = await workflowRepository.findVersion(workflowId, toVersion);

    if (!targetVersion) throw new NotFoundError(`Version ${toVersion} not found`);
    if (!targetVersion.isPublished) {
      throw new ValidationError('Cannot roll back to a version that was never published');
    }

    const updated = await workflowRepository.setCurrentVersion(workflowId, toVersion);
    await auditService.workflowRolledBack(userId, organizationId, workflowId, toVersion);

    return updated;
  },

  async listVersions(workflowId: string) {
    await this.getById(workflowId);
    return await workflowRepository.listVersions(workflowId);
  },

  async archive(workflowId: string): Promise<Workflow> {
    return await workflowRepository.update(workflowId, { status: 'ARCHIVED' });
  },

  async delete(id: string): Promise<void> {
    await this.getById(id);
    await workflowRepository.softDelete(id);
  },

  // Triggers

  async addTrigger(workflowId: string, type: TriggerType, config: Record<string, unknown>) {
    await this.getById(workflowId);
    return await workflowTriggerRepository.create({
      workflow: { connect: { id: workflowId } },
      type,
      config: config as never,
    });
  },

  async listTriggers(workflowId: string) {
    await this.getById(workflowId);
    return await workflowTriggerRepository.findByWorkflow(workflowId);
  },

  async removeTrigger(triggerId: string) {
    return await workflowTriggerRepository.softDelete(triggerId);
  },
};
