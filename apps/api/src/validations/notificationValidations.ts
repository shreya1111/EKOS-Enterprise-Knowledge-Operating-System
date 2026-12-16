import { z } from 'zod';

export const createNotificationTemplateSchema = z.object({
  body: z.object({
    name: z.string().min(1, 'Template name is required'),
    channel: z.enum(['IN_APP', 'EMAIL', 'SLACK', 'TEAMS', 'WEBHOOK', 'SMS']),
    subject: z.string().optional(),
    body: z.string().min(1, 'Template body is required'),
  }),
});

export const sendNotificationSchema = z.object({
  body: z.object({
    channel: z.enum(['IN_APP', 'EMAIL', 'SLACK', 'TEAMS', 'WEBHOOK', 'SMS']),
    to: z.string().min(1, 'Destination is required'),
    userId: z.string().uuid().optional(),
    subject: z.string().optional(),
    body: z.string().optional(),
    templateId: z.string().uuid().optional(),
    variables: z.record(z.unknown()).optional(),
  }),
});
