import { z } from 'zod';

export const createApprovalSchema = z.object({
  body: z.object({
    title: z.string().min(1, 'Title is required'),
    description: z.string().optional(),
    type: z.enum(['SINGLE', 'MULTI_LEVEL', 'PARALLEL', 'SEQUENTIAL']),
    approverIds: z.array(z.string().uuid()).min(1, 'At least one approver is required'),
    timeoutHours: z.number().int().positive().optional(),
    escalateToId: z.string().uuid().optional(),
  }),
});

export const decideApprovalStepSchema = z.object({
  body: z.object({
    decision: z.enum(['APPROVED', 'REJECTED']),
    comment: z.string().optional(),
  }),
  params: z.object({
    stepId: z.string().uuid('Invalid approval step ID'),
  }),
});
