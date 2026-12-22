import axios from 'axios';
import { logger } from '@/utils/logger';
import { workflowConfig } from '@/config/workflowConfig';
import { NotificationChannelHandler, NotificationPayload } from './notificationChannel';

/**
 * Slack notification via Incoming Webhook URL. `payload.to` may override
 * the organization-wide default webhook (configured via SLACK_WEBHOOK_URL)
 * when a workflow's notification action specifies a channel-specific hook.
 */
export class SlackChannel implements NotificationChannelHandler {
  readonly channel = 'SLACK';

  async send(payload: NotificationPayload): Promise<void> {
    const webhookUrl = payload.to || workflowConfig.notifications.slackWebhookUrl;
    if (!webhookUrl) {
      throw new Error('No Slack webhook URL configured or provided');
    }

    await axios.post(
      webhookUrl,
      { text: payload.subject ? `*${payload.subject}*\n${payload.body}` : payload.body },
      { timeout: 15000 }
    );
    logger.info('Slack notification sent');
  }
}
