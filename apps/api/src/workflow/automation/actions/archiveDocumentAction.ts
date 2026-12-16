import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { aiServiceClient } from '@/services/aiServiceClient';

/** "Archive Document" action: calls apps/ai's existing document delete/soft-delete endpoint. */
class ArchiveDocumentAction implements ActionExecutor {
  readonly type = 'action:archive_document';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as { documentId: string };

    if (!context.accessToken) {
      return { output: null, error: 'archive_document requires an authenticated accessToken in the execution context' };
    }

    const result = await aiServiceClient.archiveDocument(context.accessToken, context.organizationId, config.documentId);
    return { output: { documentId: config.documentId, result } };
  }
}

actionExecutorRegistry.register(new ArchiveDocumentAction());
