/** Base interface every notification channel implementation satisfies. */
export interface NotificationPayload {
  to: string; // email address, webhook URL, phone number, or userId depending on channel
  subject?: string;
  body: string;
  metadata?: Record<string, unknown>;
}

export interface NotificationChannelHandler {
  readonly channel: string;
  send(payload: NotificationPayload): Promise<void>;
}
