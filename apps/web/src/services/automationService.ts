import api from '@/lib/api';

// Phase 5: Approvals, Notifications, Analytics, and Reports API clients.

export type ApprovalType = 'SINGLE' | 'MULTI_LEVEL' | 'PARALLEL' | 'SEQUENTIAL';
export type ApprovalStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'EXPIRED' | 'ESCALATED';
export type NotificationChannel = 'IN_APP' | 'EMAIL' | 'SLACK' | 'TEAMS' | 'WEBHOOK' | 'SMS';
export type ReportType = 'WORKFLOW' | 'USER' | 'DEPARTMENT' | 'EXECUTION' | 'AI_USAGE' | 'COMPLIANCE';
export type ReportFormat = 'PDF' | 'EXCEL' | 'CSV';

export interface ApprovalStep {
  id: string;
  approvalRequestId: string;
  approverId: string;
  level: number;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'SKIPPED';
  comment?: string;
  decidedAt?: string;
  approvalRequest?: ApprovalRequest;
}

export interface ApprovalRequest {
  id: string;
  title: string;
  description?: string;
  type: ApprovalType;
  status: ApprovalStatus;
  timeoutAt?: string;
  createdAt: string;
  steps?: ApprovalStep[];
}

export interface AppNotification {
  id: string;
  channel: NotificationChannel;
  subject?: string;
  body: string;
  status: 'PENDING' | 'SENT' | 'FAILED' | 'RETRYING';
  createdAt: string;
}

export interface Report {
  id: string;
  name: string;
  type: ReportType;
  format: ReportFormat;
  status: 'PENDING' | 'GENERATING' | 'COMPLETED' | 'FAILED';
  createdAt: string;
  completedAt?: string;
  errorMessage?: string;
}

export interface AnalyticsSummary {
  range: string;
  workflow: {
    total: number;
    statusCounts: Record<string, number>;
    successRate: number | null;
    failed: number;
    averageDurationMs: number | null;
    executionsPerDay: Array<{ day: string; count: number }>;
  };
  tasks: { total: number; completed: number; completionRate: number | null };
  approvals: { total: number; statusCounts: Record<string, number>; approvalRate: number | null };
  notifications: { byChannel: Record<string, number> };
  aiUsage: { searchQueries: number; chatMessages: number; agentMessages: number };
  documents: Record<string, number>;
}

export const approvalService = {
  async myPending() {
    const res = await api.get('/approvals/my-pending');
    return res.data.data.steps as ApprovalStep[];
  },

  async list(params: { page?: number; pageSize?: number; status?: ApprovalStatus } = {}) {
    const res = await api.get('/approvals', { params });
    return res.data.data as { requests: ApprovalRequest[]; total: number };
  },

  async getById(id: string) {
    const res = await api.get(`/approvals/${id}`);
    return res.data.data.request as ApprovalRequest;
  },

  async create(input: { title: string; description?: string; type: ApprovalType; approverIds: string[]; timeoutHours?: number; escalateToId?: string }) {
    const res = await api.post('/approvals', input);
    return res.data.data.request as ApprovalRequest;
  },

  async decide(stepId: string, decision: 'APPROVED' | 'REJECTED', comment?: string) {
    const res = await api.post(`/approvals/steps/${stepId}/decide`, { decision, comment });
    return res.data.data.step as ApprovalStep;
  },
};

export const notificationService = {
  async list(params: { page?: number; pageSize?: number; unreadOnly?: boolean } = {}) {
    const res = await api.get('/notifications', { params });
    return res.data.data as { notifications: AppNotification[]; total: number };
  },

  async markRead(id: string) {
    const res = await api.patch(`/notifications/${id}/read`);
    return res.data.data.notification as AppNotification;
  },

  async listTemplates() {
    const res = await api.get('/notifications/templates');
    return res.data.data.templates as Array<{ id: string; name: string; channel: NotificationChannel; subject?: string; body: string }>;
  },
};

export const analyticsService = {
  async summary(range?: '24h' | '7d' | '30d' | '90d') {
    const res = await api.get('/analytics', { params: { range } });
    return res.data.data as AnalyticsSummary;
  },
};

export const reportService = {
  async list(params: { page?: number; pageSize?: number } = {}) {
    const res = await api.get('/reports', { params });
    return res.data.data as { reports: Report[]; total: number };
  },

  async generate(input: { type: ReportType; format: ReportFormat; name: string; filters?: Record<string, unknown> }) {
    const res = await api.post('/reports/generate', input);
    return res.data.data.report as Report;
  },

  async getById(id: string) {
    const res = await api.get(`/reports/${id}`);
    return res.data.data.report as Report;
  },

  downloadUrl(id: string) {
    return `/reports/${id}/download`;
  },

  async download(id: string): Promise<Blob> {
    const res = await api.get(`/reports/${id}/download`, { responseType: 'blob' });
    return res.data as Blob;
  },
};
