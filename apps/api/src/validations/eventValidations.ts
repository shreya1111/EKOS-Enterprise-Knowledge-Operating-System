import { z } from 'zod';

export const dispatchEventSchema = z.object({
  body: z.object({
    type: z.enum(['DOCUMENT_UPLOADED', 'DOCUMENT_UPDATED', 'CHAT_COMPLETED', 'SEARCH_EXECUTED']),
    payload: z.record(z.unknown()).default({}),
  }),
});
