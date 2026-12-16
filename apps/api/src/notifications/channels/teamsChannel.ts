import axios from 'axios';
import { logger } from '@/utils/logger';
import { workflowConfig } from '@/config/workflowConfig';
import { NotificationChannelHandler, NotificationPayload } from './notificationChannel';

/** Microsoft Teams notification via Incoming Webhook connector (MessageCard format). */
export class TeamsChannel implements NotificationChannelHandler {
  readonly channel = 'TEAMS';

  async send(payload: NotificationPayload): Promise<void> {
    const webhookUrl = payload.to || workflowConfig.notifications.teamsWebhookUrl;
    if (!webhookUrl) {
      throw new Error('No Teams webhook URL configured or provided');
    }

    await axios.post(
      webhookUrl,
      {
        '@type': 'MessageCard',
        '@context': 'http://schema.org/extensions',
        summary: payload.subject || 'EKOS Notification',
        title: payload.subject || 'EKOS Notification',
        text: payload.body,
      },
      { timeout: 15000 }
    );
    logger.info('Teams notification sent');
  }
}
