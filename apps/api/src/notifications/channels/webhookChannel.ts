import axios from 'axios';
import { logger } from '@/utils/logger';
import { NotificationChannelHandler, NotificationPayload } from './notificationChannel';

/** Generic outbound webhook notification: POSTs a JSON payload to `payload.to` (the target URL). */
export class WebhookChannel implements NotificationChannelHandler {
  readonly channel = 'WEBHOOK';

  async send(payload: NotificationPayload): Promise<void> {
    await axios.post(
      payload.to,
      {
        subject: payload.subject,
        body: payload.body,
        metadata: payload.metadata,
      },
      { timeout: 15000 }
    );
    logger.info('Webhook notification sent', { url: payload.to });
  }
}
