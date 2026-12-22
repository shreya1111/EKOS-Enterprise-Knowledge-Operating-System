import { z } from 'zod';

export const generateReportSchema = z.object({
  body: z.object({
    type: z.enum(['WORKFLOW', 'USER', 'DEPARTMENT', 'EXECUTION', 'AI_USAGE', 'COMPLIANCE']),
    format: z.enum(['PDF', 'EXCEL', 'CSV']),
    name: z.string().min(1, 'Report name is required'),
    filters: z.record(z.unknown()).optional(),
  }),
});
