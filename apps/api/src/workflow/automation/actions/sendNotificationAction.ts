import { ActionExecutor, actionExecutorRegistry } from './actionExecutor';
import { ExecutionContext, NodeExecutionResult, WorkflowNodeData } from '@/types/workflow';
import { resolveConfig } from '@/workflow/engine/templateResolver';
import { notificationService } from '@/services/notificationService';
import { NotificationChannel } from '@prisma/client';

class SendNotificationAction implements ActionExecutor {
  readonly type = 'action:send_notification';

  async execute(data: WorkflowNodeData, context: ExecutionContext): Promise<NodeExecutionResult> {
    const config = resolveConfig(data.config, context) as {
      channel: NotificationChannel;
      to: string;
      userId?: string;
      subject?: string;
      body?: string;
      templateId?: string;
      variables?: Record<string, unknown>;
    };

    const notification = await notificationService.send({
      organizationId: context.organizationId,
      userId: config.userId,
      channel: config.channel,
      to: config.to,
      subject: config.subject,
      body: config.body,
      templateId: config.templateId,
      variables: config.variables,
    });

    return { output: { notificationId: notification.id, status: notification.status } };
  }
}

actionExecutorRegistry.register(new SendNotificationAction());
