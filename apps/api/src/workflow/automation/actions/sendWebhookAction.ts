import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { notificationService } from '@/services/notificationService';

class SendWebhookAction implements ActionExecutor {
  readonly type = 'action:send_webhook';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      url: string;
      body?: string;
      subject?: string;
    };

    const notification = await notificationService.send({
      organizationId: context.organizationId,
      channel: 'WEBHOOK',
      to: config.url,
      subject: config.subject,
      body: config.body ?? JSON.stringify(context.nodeOutputs),
    });

    return { output: { notificationId: notification.id, status: notification.status } };
  }
}

actionExecutorRegistry.register(new SendWebhookAction());
