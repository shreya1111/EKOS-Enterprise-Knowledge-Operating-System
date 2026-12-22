import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { aiServiceClient } from '@/services/aiServiceClient';

/**
 * "Call AI" action node: the workflow engine's ONLY integration point with
 * AI functionality. Delegates entirely to `aiServiceClient`, which calls
 * the existing Phase 3/4 REST APIs over HTTP -- no AI logic lives here.
 */
class CallAiAction implements ActionExecutor {
  readonly type = 'action:call_ai';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      capability: 'chat' | 'search' | 'agent_chat' | 'graph_search';
      input: Record<string, unknown>;
    };

    if (!context.accessToken) {
      return { output: null, error: 'call_ai requires an authenticated accessToken in the execution context' };
    }

    const result = await aiServiceClient.invoke(
      context.accessToken,
      context.organizationId,
      config.capability,
      config.input
    );

    return { output: { result } };
  }
}

actionExecutorRegistry.register(new CallAiAction());
