import { z } from 'zod';

export const createOrganizationSchema = z.object({
  body: z.object({
    name: z.string().min(1, 'Organization name is required'),
    description: z.string().optional(),
    logoUrl: z.string().url('Invalid URL').optional(),
  }),
});

export const updateOrganizationSchema = z.object({
  body: z.object({
    name: z.string().min(1).optional(),
    description: z.string().optional(),
    logoUrl: z.string().url('Invalid URL').optional(),
  }),
  params: z.object({
    id: z.string().uuid('Invalid organization ID'),
  }),
});

export const inviteUserSchema = z.object({
  body: z.object({
    userId: z.string().uuid('Invalid user ID'),
    roleSlug: z.string().default('employee'),
  }),
  params: z.object({
    id: z.string().uuid('Invalid organization ID'),
  }),
});
