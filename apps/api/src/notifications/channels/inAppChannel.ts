import { NotificationChannelHandler, NotificationPayload } from './notificationChannel';

/**
 * In-app notifications are "sent" simply by existing as a Notification row
 * with channel=IN_APP -- the Notification Center reads them directly via
 * GET /notifications. No external delivery step is needed, so this handler
 * is a no-op that always succeeds (kept as an explicit channel
 * implementation for consistency/testability rather than special-casing
 * IN_APP in the dispatcher).
 */
export class InAppChannel implements NotificationChannelHandler {
  readonly channel = 'IN_APP';

  async send(_payload: NotificationPayload): Promise<void> {
    // No-op: the Notification row itself is the delivery mechanism.
    return;
  }
}
