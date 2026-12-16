import { logger } from '@/utils/logger';
import { NotificationChannelHandler, NotificationPayload } from './notificationChannel';

/**
 * SMS channel: interface only, per Phase 5 scope ("SMS (interface only)").
 * Implements the same `NotificationChannelHandler` contract as every other
 * channel so the dispatcher and REST API treat SMS uniformly, but does not
 * integrate a real SMS provider (Twilio, SNS, etc). Wiring a provider here
 * later requires no changes to the dispatcher or callers -- only this file.
 */
export class SmsChannel implements NotificationChannelHandler {
  readonly channel = 'SMS';

  async send(payload: NotificationPayload): Promise<void> {
    logger.warn('SMS channel is interface-only and not connected to a provider; notification not sent', {
      to: payload.to,
    });
    throw new Error('SMS channel is not implemented (interface only). Configure a provider to enable delivery.');
  }
}
