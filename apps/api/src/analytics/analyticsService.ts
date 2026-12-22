import { workflowExecutionRepository } from '@/repositories/workflowExecutionRepository';
import { workflowTaskRepository } from '@/repositories/workflowTaskRepository';
import { approvalRepository } from '@/repositories/approvalRepository';
import { notificationRepository } from '@/repositories/notificationRepository';
import { auditLogRepository } from '@/repositories/auditLogRepository';
import { prisma } from '@/config/database';

function sinceFromRange(range?: '24h' | '7d' | '30d' | '90d'): Date | undefined {
  const now = Date.now();
  switch (range) {
    case '24h':
      return new Date(now - 24 * 60 * 60 * 1000);
    case '7d':
      return new Date(now - 7 * 24 * 60 * 60 * 1000);
    case '30d':
      return new Date(now - 30 * 24 * 60 * 60 * 1000);
    case '90d':
      return new Date(now - 90 * 24 * 60 * 60 * 1000);
    default:
      return undefined;
  }
}

export const analyticsService = {
  /** Workflow Success Rate + Execution Time + Queue-adjacent execution stats. */
  async workflowExecutionStats(organizationId: string, range?: '24h' | '7d' | '30d' | '90d') {
    const since = sinceFromRange(range);
    const [statusCounts, avgDurationMs, perDay] = await Promise.all([
      workflowExecutionRepository.countByStatus(organizationId, since),
      workflowExecutionRepository.averageDurationMs(organizationId, since),
      workflowExecutionRepository.executionsPerDay(organizationId, since ?? new Date(Date.now() - 30 * 24 * 60 * 60 * 1000)),
    ]);

    const total = Object.values(statusCounts).reduce((sum, n) => sum + n, 0);
    const completed = statusCounts.COMPLETED ?? 0;
    const failed = statusCounts.FAILED ?? 0;
    const successRate = total > 0 ? completed / total : null;

    return {
      total,
      statusCounts,
      successRate,
      failed,
      averageDurationMs: avgDurationMs,
      executionsPerDay: perDay.map((r) => ({ day: r.day, count: Number(r.count) })),
    };
  },

  /** Task Completion analytics. */
  async taskCompletionStats(organizationId: string, range?: '24h' | '7d' | '30d' | '90d') {
    const since = sinceFromRange(range);
    const { total, completed } = await workflowTaskRepository.completionRate(organizationId, since);
    return {
      total,
      completed,
      completionRate: total > 0 ? completed / total : null,
    };
  },

  /** Approval Statistics. */
  async approvalStats(organizationId: string, range?: '24h' | '7d' | '30d' | '90d') {
    const since = sinceFromRange(range);
    const statusCounts = await approvalRepository.statsByStatus(organizationId, since);
    const total = Object.values(statusCounts).reduce((sum, n) => sum + n, 0);
    return {
      total,
      statusCounts,
      approvalRate: total > 0 ? (statusCounts.APPROVED ?? 0) / total : null,
    };
  },

  /** Notification / Queue statistics by channel. */
  async notificationStats(organizationId: string, range?: '24h' | '7d' | '30d' | '90d') {
    const since = sinceFromRange(range);
    const byChannel = await notificationRepository.statsByChannel(organizationId, since);
    return { byChannel };
  },

  /**
   * AI Usage: reads apps/ai's `ai_search_query_logs`/`ai_chat_messages` /
   * `ai_agent_messages` tables directly via a raw read-only query, since
   * those tables are managed by Alembic (apps/ai) but live in the SAME
   * Postgres database as this Node API's Prisma-managed tables. This is a
   * read-only cross-schema-ownership query for analytics purposes only --
   * Phase 5 never writes to any `ai_*` table.
   */
  async aiUsageStats(organizationId: string, range?: '24h' | '7d' | '30d' | '90d') {
    const since = sinceFromRange(range) ?? new Date(0);

    const [searchCount, chatCount, agentCount] = await Promise.all([
      prisma.$queryRaw<Array<{ count: bigint }>>`
        SELECT COUNT(*)::bigint AS count FROM "ai_search_query_logs"
        WHERE "organization_id" = ${organizationId} AND "created_at" >= ${since}
      `,
      prisma.$queryRaw<Array<{ count: bigint }>>`
        SELECT COUNT(*)::bigint AS count FROM "ai_chat_messages"
        WHERE "organization_id" = ${organizationId} AND "created_at" >= ${since}
      `,
      prisma.$queryRaw<Array<{ count: bigint }>>`
        SELECT COUNT(*)::bigint AS count FROM "ai_agent_messages"
        WHERE "organization_id" = ${organizationId} AND "created_at" >= ${since}
      `,
    ]);

    return {
      searchQueries: Number(searchCount[0]?.count ?? 0),
      chatMessages: Number(chatCount[0]?.count ?? 0),
      agentMessages: Number(agentCount[0]?.count ?? 0),
    };
  },

  /**
   * Document Processing stats: reads apps/ai's `ai_documents` table
   * (Alembic-managed) for status breakdown, same cross-ownership read-only
   * pattern as aiUsageStats.
   */
  async documentProcessingStats(organizationId: string) {
    const rows = await prisma.$queryRaw<Array<{ processing_status: string; count: bigint }>>`
      SELECT processing_status, COUNT(*)::bigint AS count FROM "ai_documents"
      WHERE "organization_id" = ${organizationId}
      GROUP BY processing_status
    `;
    return rows.reduce((acc, r) => {
      acc[r.processing_status] = Number(r.count);
      return acc;
    }, {} as Record<string, number>);
  },

  /** User Activity: audit log action counts per user. */
  async userActivityStats(organizationId: string, range?: '24h' | '7d' | '30d' | '90d') {
    const since = sinceFromRange(range);
    return await auditLogRepository.activityByUser(organizationId, since);
  },

  /** Organization Activity: audit log action counts by resource/action type. */
  async organizationActivityStats(organizationId: string, range?: '24h' | '7d' | '30d' | '90d') {
    const since = sinceFromRange(range);
    return await auditLogRepository.activityByResource(organizationId, since);
  },
};
