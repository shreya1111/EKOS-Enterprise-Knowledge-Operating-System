import api from '@/lib/api';

// Phase 5: Workflow Automation & Analytics API client. Uses the shared axios
// instance from lib/api.ts (Node API on port 4000, with JWT +
// x-organization-id interceptors already configured).

export type WorkflowStatus = 'DRAFT' | 'PUBLISHED' | 'ARCHIVED';

export type TriggerType =
  | 'DOCUMENT_UPLOADED' | 'DOCUMENT_UPDATED' | 'CHAT_COMPLETED' | 'SEARCH_EXECUTED'
  | 'MANUAL' | 'SCHEDULED' | 'WEBHOOK' | 'API';

export type ExecutionStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';

export interface WorkflowNode {
  id: string;
  type: string;
  position: { x: number; y: number };
  data: { label?: string; config?: Record<string, unknown> };
}

export interface WorkflowEdge {
  id: string;
  source: string;
  target: string;
  sourceHandle?: string;
}

export interface WorkflowDefinition {
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
}

export interface Workflow {
  id: string;
  organizationId: string;
  name: string;
  description?: string;
  status: WorkflowStatus;
  category?: string;
  tags: string[];
  isTemplate: boolean;
  currentVersion: number;
  createdAt: string;
  updatedAt: string;
  versions?: WorkflowVersion[];
  triggers?: WorkflowTrigger[];
}

export interface WorkflowVersion {
  id: string;
  workflowId: string;
  version: number;
  definition: WorkflowDefinition;
  isPublished: boolean;
  publishedAt?: string;
  createdAt: string;
}

export interface WorkflowTrigger {
  id: string;
  workflowId: string;
  type: TriggerType;
  config: Record<string, unknown>;
  isActive: boolean;
}

export interface WorkflowExecution {
  id: string;
  workflowId: string;
  status: ExecutionStatus;
  triggerType: TriggerType;
  startedAt?: string;
  completedAt?: string;
  durationMs?: number;
  error?: string;
  createdAt: string;
  workflow?: { name: string };
  steps?: WorkflowExecutionStep[];
}

export interface WorkflowExecutionStep {
  id: string;
  nodeId: string;
  nodeType: string;
  label?: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'SKIPPED';
  output?: Record<string, unknown>;
  error?: string;
  durationMs?: number;
}

export interface QueueCounts {
  active: number;
  waiting: number;
  completed: number;
  failed: number;
  delayed: number;
  paused: number;
}

export const workflowService = {
  async list(params: { page?: number; pageSize?: number; status?: WorkflowStatus; isTemplate?: boolean } = {}) {
    const res = await api.get('/workflows', { params });
    return res.data.data as { workflows: Workflow[]; total: number; page: number; pageSize: number };
  },

  async getById(id: string) {
    const res = await api.get(`/workflows/${id}`);
    return res.data.data.workflow as Workflow;
  },

  async create(input: { name: string; description?: string; category?: string; tags?: string[]; isTemplate?: boolean; definition?: WorkflowDefinition }) {
    const res = await api.post('/workflows', input);
    return res.data.data.workflow as Workflow;
  },

  async update(id: string, input: { name?: string; description?: string; tags?: string[]; definition?: WorkflowDefinition }) {
    const res = await api.put(`/workflows/${id}`, input);
    return res.data.data.workflow as Workflow;
  },

  async remove(id: string) {
    await api.delete(`/workflows/${id}`);
  },

  async publish(id: string, version?: number) {
    const res = await api.post(`/workflows/${id}/publish`, { version });
    return res.data.data.workflow as Workflow;
  },

  async rollback(id: string, version: number) {
    const res = await api.post(`/workflows/${id}/rollback`, { version });
    return res.data.data.workflow as Workflow;
  },

  async listVersions(id: string) {
    const res = await api.get(`/workflows/${id}/versions`);
    return res.data.data.versions as WorkflowVersion[];
  },

  async execute(id: string, payload: Record<string, unknown> = {}) {
    const res = await api.post(`/workflows/${id}/execute`, { payload });
    return res.data.data as { jobId: string };
  },

  async addTrigger(id: string, type: TriggerType, config: Record<string, unknown> = {}) {
    const res = await api.post(`/workflows/${id}/triggers`, { type, config });
    return res.data.data.trigger as WorkflowTrigger;
  },

  async listTriggers(id: string) {
    const res = await api.get(`/workflows/${id}/triggers`);
    return res.data.data.triggers as WorkflowTrigger[];
  },
};

export const executionService = {
  async list(params: { page?: number; pageSize?: number; workflowId?: string; status?: ExecutionStatus } = {}) {
    const res = await api.get('/executions', { params });
    return res.data.data as { executions: WorkflowExecution[]; total: number };
  },

  async getById(id: string) {
    const res = await api.get(`/executions/${id}`);
    return res.data.data.execution as WorkflowExecution;
  },

  async cancel(id: string) {
    const res = await api.post(`/executions/${id}/cancel`);
    return res.data.data.execution as WorkflowExecution;
  },

  async queueStats() {
    const res = await api.get('/executions/queue/stats');
    return res.data.data as { queue: string; counts: QueueCounts };
  },

  async failedJobs() {
    const res = await api.get('/executions/queue/failed');
    return res.data.data.jobs as Array<{ id: string; failedReason: string; attemptsMade: number; timestamp: number }>;
  },

  async retryJob(jobId: string) {
    await api.post(`/executions/queue/failed/${jobId}/retry`);
  },
};
