import { describe, it, expect, vi, beforeEach } from 'vitest';

vi.mock('../repositories/workflowExecutionRepository', () => ({
  workflowExecutionRepository: {
    countByStatus: vi.fn().mockResolvedValue({ COMPLETED: 8, FAILED: 2, RUNNING: 0, PENDING: 0, CANCELLED: 0 }),
    averageDurationMs: vi.fn().mockResolvedValue(3500),
    executionsPerDay: vi.fn().mockResolvedValue([
      { day: new Date('2026-07-01'), count: BigInt(3) },
      { day: new Date('2026-07-02'), count: BigInt(5) },
    ]),
  },
}));

vi.mock('../repositories/workflowTaskRepository', () => ({
  workflowTaskRepository: {
    completionRate: vi.fn().mockResolvedValue({ total: 10, completed: 7 }),
  },
}));

vi.mock('../repositories/approvalRepository', () => ({
  approvalRepository: {
    statsByStatus: vi.fn().mockResolvedValue({ APPROVED: 5, REJECTED: 1, PENDING: 2 }),
  },
}));

vi.mock('../repositories/notificationRepository', () => ({
  notificationRepository: {
    statsByChannel: vi.fn().mockResolvedValue({ 'IN_APP:SENT': 15, 'EMAIL:SENT': 3, 'EMAIL:FAILED': 1 }),
  },
}));

vi.mock('../repositories/auditLogRepository', () => ({
  auditLogRepository: {
    activityByUser: vi.fn().mockResolvedValue([{ userId: 'user-1', count: 10 }, { userId: 'user-2', count: 3 }]),
    activityByResource: vi.fn().mockResolvedValue([{ resource: 'workflow', action: 'executed', count: 8 }]),
    findByOrganizationId: vi.fn().mockResolvedValue([]),
  },
}));

vi.mock('../config/database', () => ({
  prisma: {
    $queryRaw: vi.fn().mockResolvedValue([{ count: BigInt(5) }]),
  },
}));

import { analyticsService } from './analyticsService';

describe('analyticsService', () => {
  beforeEach(() => vi.clearAllMocks());

  describe('workflowExecutionStats', () => {
    it('calculates successRate correctly', async () => {
      const stats = await analyticsService.workflowExecutionStats('org-1', '7d');
      expect(stats.total).toBe(10);
      expect(stats.successRate).toBeCloseTo(0.8);
      expect(stats.failed).toBe(2);
      expect(stats.averageDurationMs).toBe(3500);
    });

    it('maps executionsPerDay BigInt to Number', async () => {
      const stats = await analyticsService.workflowExecutionStats('org-1');
      expect(stats.executionsPerDay[0].count).toBe(3);
      expect(typeof stats.executionsPerDay[0].count).toBe('number');
    });

    it('returns null successRate when total is 0', async () => {
      const { workflowExecutionRepository } = await import('../repositories/workflowExecutionRepository');
      vi.mocked(workflowExecutionRepository.countByStatus).mockResolvedValueOnce({});
      const stats = await analyticsService.workflowExecutionStats('org-1');
      expect(stats.successRate).toBeNull();
      expect(stats.total).toBe(0);
    });
  });

  describe('taskCompletionStats', () => {
    it('calculates completion rate', async () => {
      const stats = await analyticsService.taskCompletionStats('org-1');
      expect(stats.total).toBe(10);
      expect(stats.completed).toBe(7);
      expect(stats.completionRate).toBeCloseTo(0.7);
    });
  });

  describe('approvalStats', () => {
    it('calculates approval rate', async () => {
      const stats = await analyticsService.approvalStats('org-1');
      expect(stats.total).toBe(8);
      expect(stats.approvalRate).toBeCloseTo(5 / 8);
    });
  });

  describe('notificationStats', () => {
    it('returns channel breakdown', async () => {
      const stats = await analyticsService.notificationStats('org-1');
      expect(stats.byChannel['IN_APP:SENT']).toBe(15);
      expect(stats.byChannel['EMAIL:FAILED']).toBe(1);
    });
  });

  describe('aiUsageStats', () => {
    it('converts BigInt counts to numbers', async () => {
      const stats = await analyticsService.aiUsageStats('org-1', '30d');
      // $queryRaw mock returns [{count: BigInt(5)}] for all three calls
      expect(stats.searchQueries).toBe(5);
      expect(typeof stats.searchQueries).toBe('number');
    });
  });

  describe('userActivityStats', () => {
    it('returns activity array', async () => {
      const stats = await analyticsService.userActivityStats('org-1');
      expect(stats).toHaveLength(2);
      expect(stats[0]).toHaveProperty('userId');
      expect(stats[0]).toHaveProperty('count');
    });
  });
});
