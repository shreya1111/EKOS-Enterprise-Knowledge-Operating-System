/**
 * Base interface for a workflow action executor, plus the registry that
 * maps `WorkflowNodeType` action names to their implementation. Mirrors the
 * Phase 4 agent tool framework's registry pattern (name -> executor) for
 * consistency across the codebase, adapted to Node/TypeScript conventions
 * (interface + Map instead of an ABC).
 */
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';

export interface ActionExecutor {
  readonly type: string;
  execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult>;
}

class ActionExecutorRegistry {
  private readonly executors = new Map<string, ActionExecutor>();

  register(executor: ActionExecutor): void {
    this.executors.set(executor.type, executor);
  }

  get(type: string): ActionExecutor {
    const executor = this.executors.get(type);
    if (!executor) {
      throw new Error(`No action executor registered for node type: ${type}`);
    }
    return executor;
  }

  has(type: string): boolean {
    return this.executors.has(type);
  }

  list(): string[] {
    return Array.from(this.executors.keys());
  }
}

export const actionExecutorRegistry = new ActionExecutorRegistry();
