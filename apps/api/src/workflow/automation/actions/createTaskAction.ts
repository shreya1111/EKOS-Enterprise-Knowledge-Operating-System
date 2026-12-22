import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { workflowTaskRepository } from '@/repositories/workflowTaskRepository';

/** "Create Task" action node: creates a WorkflowTask row. */
class CreateTaskAction implements ActionExecutor {
  readonly type = 'action:create_task';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      title: string;
      description?: string;
      assignedToId?: string;
      priority?: string;
      dueDate?: string;
    };

    const task = await workflowTaskRepository.create({
      execution: { connect: { id: context.executionId } },
      organization: { connect: { id: context.organizationId } },
      title: config.title,
      description: config.description,
      priority: config.priority ?? 'normal',
      dueDate: config.dueDate ? new Date(config.dueDate) : undefined,
      ...(config.assignedToId ? { assignedTo: { connect: { id: config.assignedToId } } } : {}),
    });

    return { output: { taskId: task.id, status: task.status } };
  }
}

actionExecutorRegistry.register(new CreateTaskAction());
