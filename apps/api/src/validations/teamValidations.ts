import { z } from 'zod';

export const createTeamSchema = z.object({
  body: z.object({
    name: z.string().min(1, 'Team name is required'),
    description: z.string().optional(),
  }),
});

export const updateTeamSchema = z.object({
  body: z.object({
    name: z.string().min(1).optional(),
    description: z.string().optional(),
  }),
  params: z.object({
    id: z.string().uuid('Invalid team ID'),
  }),
});

export const addTeamMemberSchema = z.object({
  body: z.object({
    userId: z.string().uuid('Invalid user ID'),
    roleSlug: z.string().default('employee'),
  }),
  params: z.object({
    id: z.string().uuid('Invalid team ID'),
  }),
});

export const removeTeamMemberSchema = z.object({
  body: z.object({
    userId: z.string().uuid('Invalid user ID'),
  }),
  params: z.object({
    id: z.string().uuid('Invalid team ID'),
  }),
});
