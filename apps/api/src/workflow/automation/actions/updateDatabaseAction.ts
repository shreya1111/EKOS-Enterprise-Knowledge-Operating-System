import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { workflowTaskRepository } from '@/repositories/workflowTaskRepository';
import { TaskStatus } from '@prisma/client';

/**
 * "Update Database" action node.
 *
 * Deliberately scoped to a fixed allow-list of updatable entities (today:
 * `workflow_task` status/priority) rather than accepting an arbitrary
 * table/column/value triple from workflow JSON. Executing dynamically
 * constructed SQL/Prisma calls driven entirely by user-editable workflow
 * definitions would be a significant injection and data-integrity risk
 * (any org member with workflow-edit permission could otherwise mutate any
 * row in any table). Extending the allow-list requires a code change, which
 * keeps this action auditable and safe by construction.
 */
class UpdateDatabaseAction implements ActionExecutor {
  readonly type = 'action:update_database';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      entity: 'workflow_task';
      id: string;
      updates: { status?: TaskStatus; priority?: string };
    };

    if (config.entity !== 'workflow_task') {
      return { output: null, error: `update_database: unsupported entity '${config.entity}'` };
    }

    const task = await workflowTaskRepository.update(config.id, config.updates);
    return { output: { taskId: task.id, status: task.status, priority: task.priority } };
  }
}

actionExecutorRegistry.register(new UpdateDatabaseAction());
