import { z } from 'zod';

const nodeSchema = z.object({
  id: z.string(),
  type: z.string(),
  position: z.object({ x: z.number(), y: z.number() }),
  data: z.object({
    label: z.string().optional(),
    config: z.record(z.unknown()).optional(),
  }),
});

const edgeSchema = z.object({
  id: z.string(),
  source: z.string(),
  target: z.string(),
  sourceHandle: z.string().optional(),
});

const definitionSchema = z.object({
  nodes: z.array(nodeSchema),
  edges: z.array(edgeSchema),
});

export const createWorkflowSchema = z.object({
  body: z.object({
    name: z.string().min(1, 'Workflow name is required'),
    description: z.string().optional(),
    category: z.string().optional(),
    tags: z.array(z.string()).optional(),
    isTemplate: z.boolean().optional(),
    definition: definitionSchema.optional(),
  }),
});

export const updateWorkflowSchema = z.object({
  body: z.object({
    name: z.string().min(1).optional(),
    description: z.string().optional(),
    category: z.string().optional(),
    tags: z.array(z.string()).optional(),
    definition: definitionSchema.optional(),
  }),
  params: z.object({
    id: z.string().uuid('Invalid workflow ID'),
  }),
});

export const publishWorkflowSchema = z.object({
  body: z.object({
    version: z.number().int().positive().optional(),
  }),
  params: z.object({
    id: z.string().uuid('Invalid workflow ID'),
  }),
});

export const rollbackWorkflowSchema = z.object({
  body: z.object({
    version: z.number().int().positive(),
  }),
  params: z.object({
    id: z.string().uuid('Invalid workflow ID'),
  }),
});

export const executeWorkflowSchema = z.object({
  body: z.object({
    payload: z.record(z.unknown()).optional(),
    priority: z.number().int().optional(),
  }),
  params: z.object({
    id: z.string().uuid('Invalid workflow ID'),
  }),
});

export const addTriggerSchema = z.object({
  body: z.object({
    type: z.enum([
      'DOCUMENT_UPLOADED',
      'DOCUMENT_UPDATED',
      'CHAT_COMPLETED',
      'SEARCH_EXECUTED',
      'MANUAL',
      'SCHEDULED',
      'WEBHOOK',
      'API',
    ]),
    config: z.record(z.unknown()).default({}),
  }),
  params: z.object({
    id: z.string().uuid('Invalid workflow ID'),
  }),
});
