import axios from 'axios';
import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';

/** Generic "Call API" action node: makes an arbitrary HTTP request to a configured URL. */
class CallApiAction implements ActionExecutor {
  readonly type = 'action:call_api';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      url: string;
      method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
      headers?: Record<string, string>;
      body?: unknown;
    };

    try {
      const response = await axios.request({
        url: config.url,
        method: config.method ?? 'GET',
        headers: config.headers,
        data: config.body,
        timeout: 30000,
      });

      return { output: { status: response.status, data: response.data } };
    } catch (error) {
      const message = (error as Error).message;
      return { output: null, error: `call_api failed: ${message}` };
    }
  }
}

actionExecutorRegistry.register(new CallApiAction());
