import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { workflowTaskRepository } from '@/repositories/workflowTaskRepository';

/**
 * "Assign User" action node: assigns a user to a task created earlier in
 * this same execution (referenced via `{{node.<create_task_node_id>.taskId}}`).
 */
class AssignUserAction implements ActionExecutor {
  readonly type = 'action:assign_user';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      taskId: string;
      userId: string;
    };

    if (!config.taskId || !config.userId) {
      return { output: null, error: 'assign_user requires both taskId and userId' };
    }

    const task = await workflowTaskRepository.update(config.taskId, {
      assignedTo: { connect: { id: config.userId } },
    });

    return { output: { taskId: task.id, assignedToId: config.userId } };
  }
}

actionExecutorRegistry.register(new AssignUserAction());
