import nodemailer, { Transporter } from 'nodemailer';
import { logger } from '@/utils/logger';
import { workflowConfig } from '@/config/workflowConfig';
import { NotificationChannelHandler, NotificationPayload } from './notificationChannel';

export class EmailChannel implements NotificationChannelHandler {
  readonly channel = 'EMAIL';
  private transporter: Transporter | null = null;

  private getTransporter(): Transporter {
    if (this.transporter) return this.transporter;

    const { host, port, user, password } = workflowConfig.notifications.smtp;
    if (!host) {
      throw new Error('SMTP_HOST is not configured; cannot send email notifications');
    }

    this.transporter = nodemailer.createTransport({
      host,
      port,
      secure: port === 465,
      auth: user ? { user, pass: password } : undefined,
    });
    return this.transporter;
  }

  async send(payload: NotificationPayload): Promise<void> {
    const transporter = this.getTransporter();
    await transporter.sendMail({
      from: workflowConfig.notifications.emailFromAddress,
      to: payload.to,
      subject: payload.subject || '(no subject)',
      text: payload.body,
    });
    logger.info('Email notification sent', { to: payload.to });
  }
}
