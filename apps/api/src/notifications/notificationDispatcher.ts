import { NotificationChannel } from '@prisma/client';
import { NotificationChannelHandler } from './channels/notificationChannel';
import { InAppChannel } from './channels/inAppChannel';
import { EmailChannel } from './channels/emailChannel';
import { SlackChannel } from './channels/slackChannel';
import { TeamsChannel } from './channels/teamsChannel';
import { WebhookChannel } from './channels/webhookChannel';
import { SmsChannel } from './channels/smsChannel';

/** Maps NotificationChannel enum values to their handler implementation. */
class NotificationDispatcher {
  private readonly handlers = new Map<NotificationChannel, NotificationChannelHandler>([
    ['IN_APP', new InAppChannel()],
    ['EMAIL', new EmailChannel()],
    ['SLACK', new SlackChannel()],
    ['TEAMS', new TeamsChannel()],
    ['WEBHOOK', new WebhookChannel()],
    ['SMS', new SmsChannel()],
  ]);

  getHandler(channel: NotificationChannel): NotificationChannelHandler {
    const handler = this.handlers.get(channel);
    if (!handler) {
      throw new Error(`No notification handler registered for channel: ${channel}`);
    }
    return handler;
  }
}

export const notificationDispatcher = new NotificationDispatcher();
