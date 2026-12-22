import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { notificationService } from '@/services/notificationService';

/** Dedicated "Send Email" action (distinct from generic send_notification for builder clarity). */
class SendEmailAction implements ActionExecutor {
  readonly type = 'action:send_email';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      to: string;
      subject: string;
      body: string;
    };

    const notification = await notificationService.send({
      organizationId: context.organizationId,
      channel: 'EMAIL',
      to: config.to,
      subject: config.subject,
      body: config.body,
    });

    return { output: { notificationId: notification.id, status: notification.status } };
  }
}

actionExecutorRegistry.register(new SendEmailAction());
